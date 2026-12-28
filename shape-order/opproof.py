"""Offline cross-check for the seven -O3 images. Use python -I -B.

With a receipt, compare it read-only. Without one, print the reconstructed
receipt to stdout. Extra diagnostics go to stderr. Register fields and
reuse checks below apply only to this fixed instruction form and toolchain.
Static annotations are not hardware counters or a performance result.
"""
import argparse
from collections import Counter
import ctypes
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
SOURCES = {
    'q0': '3966b6d90dfb73cfc9e13bb72b591bf194e87da048c22e621e614cb7be2fecf3',
    'r4': '432c14a4de5e6eaedce79480cca4d1b963e5a1493e117efb6af1abf15c698889',
    's4': '5587dee47a6d880be8bd96070a19104a8bf6c2f60bd00bbbcadefd3fd34593ac',
    'r2': 'e1cb783b94d12d63a61b930b1a12465170899a77c14759858cca6a88ff0bd17b',
    's2': '8e04bc0f2ae1eeed4aa8c6664e74904415227fb35d4d1b15835635832496cad3',
    'r8': 'e1ea5088f5dfd4bebab8908049b277b3b986a4db4d3030b15a14aad83c922e40',
    's8': 'f08c2e0b672ea652feadce09ef90a3efd593d9e96166209128401a78c613e212',
}
OP = 'OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X '


def check(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    return sha256(data).hexdigest()


def read(path, expected):
    data = path.read_bytes()
    check(digest(data) == expected, path.name + ' digest')
    return data


def source(tag, path, h, w):
    text = read(path, SOURCES[tag]).decode('ascii')
    # Verify the source order separately. The scheduler can reorder OMMA.
    calls = re.findall(r'    op\(acc\[(\d+)\],a(?:\[0\])?\[(\d+)\],'
                       r'b(?:\[0\])?\[(\d+)\],m\[(\d+)\],s,s\);', text)
    expected = [(w*i+j, i, j, i) for i in range(h)
                for j in (reversed(range(w)) if tag.startswith('s') and i % 2 else range(w))]
    check([tuple(map(int, row)) for row in calls] == expected, tag+' source map')
    return text


def decode(asm, b):
    # Little-endian byte offsets from the two 64-bit cuobjdump words.
    check(len(b) == 16 and b[:2] == b'\x7f\x74' and b[7] >> 4 == 7 and
          b[9:13] == b'\x3e\x01\x00\x00' and b[6] & 15 in (0, 8) and
          b[15] in (0, 8), 'unexpected OMMA encoding')
    d, a, v, c, m, s = b[2], b[3], b[4], b[8], b[5], (b[6] >> 4) | ((b[7] & 15) << 4)
    rb, rs = bool(b[15] & 8), bool(b[6] & 8)   # bits 123 and 51
    args = [f'R{x}' for x in (d, a, v, c, m, s)]
    if rb:
        args[2] += '.reuse'
    if rs:
        args[5] += '.reuse'
    check(asm == OP + ', '.join(args + ['URZ', '0x0']), 'operand or reuse mismatch')
    return d, a, v, c, m, s, rb, rs


def chains(section, h, w, repeats):
    words = [(i, decode(asm, b)) for i, (asm, b) in enumerate(section) if asm.startswith('OMMA.')]
    pairs = Counter((x[1], x[2]) for _, x in words)
    aa, bb = {a for a, _ in pairs}, {v for _, v in pairs}
    check(len(aa) == h and len(bb) == w and
          pairs == Counter({p: repeats for p in product(aa, bb)}), 'Cartesian multiplicities')
    start, meta, scales = {}, {}, set()
    b_reuse = s_reuse = rotations = 0
    for j, (slot, (d, a, v, c, m, s, rb, rs)) in enumerate(words):
        start.setdefault((a, v), c)
        check(meta.setdefault(a, m) == m, 'A/metadata pairing')
        scales.add(s)
        # Count adjacency of physical instructions, not filtered OMMA rows.
        adjacent = j+1 < len(words) and words[j+1][0] == slot+1
        check(rb == (adjacent and words[j+1][1][2] == v), 'B reuse adjacency')
        check(rs == (0 < j < len(words)-1), 'scale reuse location')
        b_reuse += rb
        s_reuse += rs
        rotations += d != c
    check(len(set(meta.values())) == h and len(scales) == 1, 'metadata/scale count')
    # Each A, B and accumulator spans four registers. The paired register
    # following each metadata word holds the replicated scale in these images.
    aux = {x for m in meta.values() for x in (m, m+1)}
    check(len(aux) == 2*h and scales <= aux, 'paired register allocation')
    copies = Counter((int(dst), int(src)) for asm, _ in section
                     if (mov := re.fullmatch(r'MOV R(\d+), R(\d+)(?:\.reuse)?', asm))
                     for dst, src in [mov.groups()])
    check(copies == Counter((m+1, s) for m in meta.values() for s in scales if m+1 != s),
          'paired scale copies')
    check(len(aa | bb) == h+w and len(set(start.values())) == 16, 'fragment alias')
    inputs = aux | {r+i for r in aa | bb for i in range(4)}
    check(len(inputs) == 2*h+4*(h+w) and all(r % 4 == 0 for r in aa | bb), 'input overlap')
    # Treat all first C registers as live at entry, even before first use.
    live = start.copy()
    for _, (d, a, v, c, *_) in words:
        check(live.pop((a, v)) == c and d not in live.values(), 'broken or clobbered C chain')
        check((d | c) % 4 == 0 and not inputs.intersection(range(d, d+4)), 'output overlap')
        live[a, v] = d
    check(live == start, 'back edge')
    return (start, meta, scales), (b_reuse, s_reuse, rotations)


def audit(tag, dump, blob, log, rec, parse, raw, h, w):
    rows, hot, tail = parse(dump)
    check(raw(rows) in blob and sum(a.startswith('OMMA.') for a, _ in rows) == 272,
          tag+' cubin words')
    main, x = chains(hot, h, w, 16)
    rest, y = chains(tail, h, w, 1)
    check(main == rest, tag+' hot/tail assignment')
    ops = [a for a, _ in hot if a.startswith('OMMA.')]
    resources, = re.findall(r'Function orbit:\s*REG:(\d+) STACK:(\d+) SHARED:(\d+) LOCAL:(\d+)', dump)
    reg, stack, shared, local = map(int, resources)
    check(not (stack or shared or local) and
          re.search(r'\b0 bytes spill stores, 0 bytes spill loads\b', log), tag+' resource use')
    check(rec['unit_sha256'] == SOURCES[tag], tag+' compiler source')
    m = dict(tag=tag, reg=reg, stack=stack, loads=0, stores=0, grid=510, nt=128,
             source=rec['unit_sha256'], ptx=rec['ptx_sha256'], image=digest(blob),
             text=digest(raw(rows)), loop=digest(raw(hot)), mma=len(ops),
             loop_slots=len(hot), tail_slots=len(tail),
             physical_destinations=len({b[2] for a, b in hot if a.startswith(OP)}),
             reuse_count=x[0]+x[1], matrix_assembly=digest('\n'.join(ops).encode('ascii')))
    print(tag, 'hot/tail (B.reuse, scale.reuse, D!=C)', x, y, file=sys.stderr)
    return m, (rows, hot, tail)


def compare(images, raw):
    for a, b in [('q0', 'r4'), ('r4', 's4'), ('r2', 's2'), ('r8', 's8')]:
        for region, one, two in zip(('text', 'hot', 'tail'), images[a], images[b], strict=True):
            diff = [(u, v) for (_, u), (_, v) in zip(one, two, strict=True) if u != v]
            if a == 'q0':
                check((raw(one) == raw(two)) == (region != 'text'), 'q0/r4 relation')
            both = [(u, v) for u, v in diff if u[:2] == v[:2] == b'\x7f\x74']
            print(a, b, region, 'changed slots', len(diff), 'both OMMA', len(both),
                  'A/B changed', sum(u[3:5] != v[3:5] for u, v in both),
                  'B reuse alone', sum(int.from_bytes(u, 'little') ^ int.from_bytes(v, 'little')
                                       == 1 << 123 for u, v in both), file=sys.stderr)


def run(release, nv, units, receipt, joules_dir):
    helper = joules_dir/'opcheck.py'
    read(helper, 'a2c0a901b40057c3ebbcfca9e7be6b2d7f1b332c40bc42b43463b1eab5ce1613')
    op = runpy.run_path(str(helper))
    spec = read(release/'r38/DV2-Frontier/images.json',
                '92e6ef2a1a7afb466ee2238d12653c776ae80f79c9a91341799c0dc7f00fdcbd')
    for tool, expected in json.loads(spec)['tools'].items():
        read(nv/tool, expected)
    compiler = release/'r38/DV2-Run/compile_nvrtc.py'
    read(compiler, '012df55ec9b4d3bdc85140db407805dd4aa379c03d35405433be9e8b4ea838cf')
    only = runpy.run_path(str(compiler))['compile_only']
    facts, images = {}, {}
    old = os.environ['PATH']
    try:
        os.environ['PATH'] = str(nv)+os.pathsep+old
        with os.add_dll_directory(str(nv)), tempfile.TemporaryDirectory() as tmp:
            lib = ctypes.CDLL(str(nv/'nvrtc64_130_0.dll'), winmode=0x100|0x400|0x800)
            out = Path(tmp)/'offline.cubin'
            for tag in SOURCES:
                path = release/'r61/q0.cu' if tag == 'q0' else units/(tag+'.cu')
                h = 4 if tag == 'q0' else int(tag[1])
                w = 16//h
                rec = {}
                blob, log = only(lib, source(tag, path, h, w), '-O3', record=rec)
                out.write_bytes(blob)
                dump = subprocess.check_output([str(nv/'cuobjdump.exe'), '--dump-resource-usage',
                                                '--dump-sass', str(out)], timeout=45).decode('ascii')
                facts[tag], images[tag] = audit(tag, dump, blob, log, rec, op['parse'], op['raw'], h, w)
    finally:
        os.environ['PATH'] = old
    compare(images, op['raw'])
    if receipt is None:
        print(json.dumps(facts, indent=2, sort_keys=True))
    else:
        expected = json.loads(receipt.read_bytes())
        check(facts.keys() == expected.keys(), 'receipt tags')
        for tag, m in facts.items():
            check(json.dumps(m, sort_keys=True) == json.dumps(expected[tag], sort_keys=True),
                  tag+' receipt mismatch')
        print('PASS 7 receipts, 1904 static OMMA instructions, 16 closed chains per loop')


if __name__ == '__main__':
    check(sys.flags.isolated and sys.dont_write_bytecode, 'use python -I -B')
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('release', 'nv', 'units'):
        parser.add_argument(name, type=Path)
    parser.add_argument('receipt', type=Path, nargs='?')
    parser.add_argument('--joules-dir', type=Path, default=HERE.parent/'joules')
    args = parser.parse_args()
    run(args.release.resolve(), args.nv.resolve(), args.units, args.receipt, args.joules_dir)
