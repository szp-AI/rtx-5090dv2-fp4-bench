"""Independent, compile-only audit of factorial.json. Python -I -B opcheck.py RELEASE NVRTC.

Recreate the 16 inputs without factors.py. Reconstruct every 16-byte instruction
from the two cuobjdump words, including control bits, and check the entire text
and both back edges. The XOR comparisons below describe only these images.
Static .reuse annotations do not measure traffic, latency or device performance.
"""
import argparse
import ctypes
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tempfile


def digest(data):
    return sha256(data).hexdigest()


def check(ok, what):
    if not ok:
        raise ValueError(what)


def pinned(file, expected):
    data = file.read_bytes()
    check(digest(data) == expected, file.name)
    return data


def units(release):
    bases = {
        'q': pinned(release/'r61/q0.cu', '3966b6d90dfb73cfc9e13bb72b591bf194e87da048c22e621e614cb7be2fecf3'),
        'o': pinned(release/'r38/g1/Or4x1s0O1.cu', 'c6a416dd5f950858c1082a4149c350319646151423c3f875c9da75188126a3b6')
    }
    for base, order, opt, scale in product('oq', 'cr', '13', '24'):
        src = bases[base].decode('ascii')
        span, = re.finditer(r'(^    op\(acc\[.*\n){16}', src, re.M)
        calls = []
        for i in range(16):
            r, c = divmod(i, 4)
            if order == 'c':
                r, c = c, r
            calls.append(f'    op(acc[{4*r+c}],a[0][{r}],b[0][{c}],m[{r}],s,s);\n')
        check(sorted(calls) == sorted(span.group().splitlines(True)), 'fragment mapping')
        src = src[:span.start()] + ''.join(calls) + src[span.end():]
        check(src.count('scale_vec::4X') == 1, 'scale site')
        yield base+order+opt+scale, src.replace('scale_vec::4X', 'scale_vec::'+scale+'X')


def raw(rows):
    return b''.join(binary for _, binary in rows)


def parse(listing):
    word = r'\s*/\* 0x([0-9a-f]{16}) \*/'
    pattern = r'/\*([0-9a-f]+)\*/\s+([^;\n]+);' + word + word
    rows = []
    loops = []
    for pc, asm, lo, hi in re.findall(pattern, listing):
        check(int(pc, 16) == 16*len(rows), 'address sequence')
        rows.append((asm.strip(), struct.pack('<QQ', int(lo, 16), int(hi, 16))))
        jump = re.search(r'\bBRA(?:\.U)?\b.*?0x([0-9a-f]+)$', asm.strip())
        if jump and int(jump[1], 16) < int(pc, 16):
            offset, remainder = divmod(int(jump[1], 16), 16)
            check(not remainder, 'branch alignment')
            loops.append(rows[offset:])
    check(len(loops) == 2, 'loop count')
    check([sum(op.startswith('OMMA.') for op, _ in loop) for loop in loops] == [256, 16], 'loop mix')
    return rows, loops[0], loops[1]


def audit(tag, listing, blob, log, rec, expected):
    rows, hot, tail = parse(listing)
    check(raw(rows) in blob, 'machine words')
    ops = [asm for asm, _ in hot if asm.startswith('OMMA.')]
    fields = [op.split(' ', 1)[1].split(',') for op in ops]
    counts = [sum(x.endswith('.reuse') for x in col) for col in zip(*fields, strict=True)]
    resources, = re.findall(r'Function orbit:\s*REG:(\d+) STACK:(\d+) SHARED:(\d+) LOCAL:(\d+)', listing)
    reg, stack, shared, local = map(int, resources)
    check(not (stack or shared or local), 'memory resources')
    check(re.search(r'\b0 bytes spill stores, 0 bytes spill loads\b', log), 'spills')
    facts = dict(tag=tag, reg=reg, stack=stack, loads=0, stores=0, grid=510, nt=128,
                 source=rec['unit_sha256'], ptx=rec['ptx_sha256'], image=digest(blob),
                 text=digest(raw(rows)), loop=digest(raw(hot)), mma=len(ops),
                 loop_slots=len(hot), tail_slots=len(tail), physical_destinations=len({f[0] for f in fields}),
                 reuse_count=sum(counts), matrix_assembly=digest('\n'.join(ops).encode('ascii')))
    check(facts == expected, tag+' '+str([k for k in facts if facts[k] != expected.get(k)]))
    print(tag, 'reg', reg, 'hot slots', len(hot), 'OMMA .reuse', sum(counts), counts,
          'other hot .reuse', sum(op.count('.reuse') for op, _ in hot)-sum(counts))
    return rows, hot, tail


def compare(images):
    for key in sorted({tag[:-1] for tag in images}):
        counts = []
        for small, large in zip(images[key+'2'], images[key+'4'], strict=True):
            changed = 0
            for (a, u), (b, v) in zip(small, large, strict=True):
                if a.startswith('OMMA.'):
                    check(a.replace('.E8 ', '.E8.4X ') == b and a != b, 'scale mnemonic')
                    check(int.from_bytes(u, 'little') ^ int.from_bytes(v, 'little') == (1 << 83),
                          'OMMA XOR')
                    changed += 1
                else:
                    check((a, u) == (b, v), 'non-OMMA changed')
            counts.append(changed)
        check(counts == [272, 256, 16], 'change counts')
        print(key, '2X / 4X changed slots (all, hot, tail)', counts, 'XOR lo=0 hi=0x80000')
    for order, scale in product('cr', '24'):
        left, right = [images[base+order+'3'+scale] for base in 'oq']
        check(raw(left[1]) == raw(right[1]), 'O3 main loop equality')
        print(order+'3'+scale, 'matching q/o hot loop. Full text equal', raw(left[0]) == raw(right[0]))
    for i, region in enumerate(('text', 'hot', 'tail')):
        a, b = [images[tag][i] for tag in ('qr34', 'qc34')]
        changed = [(x, y) for (x, u), (y, v) in zip(a, b, strict=True) if u != v]
        print('qr34 / qc34', region, 'different slots', len(changed), 'both OMMA',
              sum(x.startswith('OMMA.') and y.startswith('OMMA.') for x, y in changed))


def run(release, nv):
    spec = pinned(release/'r38/DV2-Frontier/images.json',
                  '92e6ef2a1a7afb466ee2238d12653c776ae80f79c9a91341799c0dc7f00fdcbd')
    for tool, expected in json.loads(spec)['tools'].items():
        pinned(nv/tool, expected)
    compiler = release/'r38/DV2-Run/compile_nvrtc.py'
    pinned(compiler, '012df55ec9b4d3bdc85140db407805dd4aa379c03d35405433be9e8b4ea838cf')
    only = runpy.run_path(str(compiler))['compile_only']
    expected = json.loads(Path(__file__).with_name('factorial.json').read_bytes())
    images = {}
    old = os.environ['PATH']
    try:
        os.environ['PATH'] = str(nv)+os.pathsep+old
        with os.add_dll_directory(str(nv)), tempfile.TemporaryDirectory() as tmp:
            lib = ctypes.CDLL(str(nv/'nvrtc64_130_0.dll'), winmode=0x100|0x400|0x800)
            f = Path(tmp)/'offline.cubin'
            for tag, src in units(release):
                rec = {}
                blob, log = only(lib, src, '-O'+tag[2], record=rec)
                f.write_bytes(blob)
                dump = subprocess.check_output([str(nv/'cuobjdump.exe'), '--dump-resource-usage',
                                                '--dump-sass', str(f)], timeout=45).decode('ascii')
                images[tag] = audit(tag, dump, blob, log, rec, expected[tag])
    finally:
        os.environ['PATH'] = old
    check(len(images) == 16 and images.keys() == expected.keys(), 'factor space')
    compare(images)


if __name__ == '__main__':
    check(sys.flags.isolated and sys.dont_write_bytecode, 'use python -I -B')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release', type=Path)
    parser.add_argument('nvrtc', type=Path)
    args = parser.parse_args()
    run(args.release.resolve(), args.nvrtc.resolve())
