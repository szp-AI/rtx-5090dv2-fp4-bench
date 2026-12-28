"""Rebuild roles on the CPU. Run python -I -B crosscheck.py ROOT NVRTC.

This checks the pinned compiler's branch and loop patterns for the supported
launch shape. It counts operations on the selected paths, ignoring address and
loop bookkeeping. It does not simulate arithmetic, issue timing or residency.
"""
import argparse
from collections import Counter
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TAGS = 'eq t8 d8 t9 d9 t10 d10 v0 u8 u9 u10'.split()
IM, DP, ST = 'IMMA.16832.U8.U8', 'IDP.4A.U8.U8', 'STG.E'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(raw):
    return sha256(raw).hexdigest()


def pinned(path, checksum):
    b = path.read_bytes()
    need(digest(b) == checksum, path.name)
    return b


def code(tag):
    src = (HERE/'split.cu').read_bytes().decode('ascii')
    if tag[0] in 'uv':
        prefix, _ = src.split('template<int H', 1)
        src = prefix + (HERE/'columns.cu').read_bytes().decode('ascii')
    d = 0 if tag == 'eq' else int(tag[1:])
    mix = int(tag[0] in 'du')
    return f'#define D {d}\n#define MIX {mix}\n' + src


def disassembly(text, blob):
    # Match the raw 128-bit instruction stream directly against the image.
    word = r'\s*/\* 0x([0-9a-f]{16}) \*/'
    inst = r'/\*([0-9a-f]+)\*/\s+([^;\n]+);' + word + word
    ops, machine = [], bytearray()
    for pc, op, lo, hi in re.findall(inst, text):
        need(int(pc, 16) == len(machine), 'instruction addresses')
        machine += struct.pack('<QQ', int(lo, 16), int(hi, 16))
        ops.append(op.strip())
    need(ops and machine in blob, 'SASS byte sequence')
    return ops


def receipt(src, blob, log, text, ops, rec, expected):
    reg, stack, shared, local = map(int, re.search(
        r'Function orbit:\s*REG:(\d+) STACK:(\d+) SHARED:(\d+) LOCAL:(\d+)', text).groups())
    need(shared == local == 0 and f'Used {reg} registers' in log, 'resources')
    frame, stores, loads = map(int, re.search(
        r'(\d+) bytes stack frame, (\d+) bytes spill stores, (\d+) bytes spill loads', log).groups())
    need(frame == stack == stores == loads == 0, 'spills')
    counts = Counter(op.split()[0] for op in ops)
    facts = dict(image=digest(blob), source=digest(src.encode('ascii')), ptx=rec['ptx_sha256'],
                 reg=reg, stack=stack, stores=stores, loads=loads, slots=len(ops),
                 imma=counts[IM], dp4a=counts[DP])
    need(facts == expected, 'receipt '+str([k for k in facts if expected.get(k) != facts[k]]))


def route(ops, tid):
    # Follow launch guards for n=8192 or n=1 up to SR_TID.X. Each remaining
    # forward branch selects a role. Record backward edges without unrolling.
    start = next(i for i, op in enumerate(ops) if op.endswith(', SR_TID.X'))
    need(ops[start-1] == '@P0 EXIT' and any('0x2000, PT' in s for s in ops[:start]),
         'launch guard')
    reg = {ops[start].split()[1][:-1]: tid}
    cond = None
    path, edges = list(range(start)), []
    pc = start
    while pc < len(ops):
        s = ops[pc]
        path.append(pc)
        if s == 'EXIT':
            break
        if m := re.fullmatch(r'SHF.R.U32.HI (R\d+), RZ, 0x7, (R\d+)', s):
            if m[2] in reg:
                reg[m[1]] = reg[m[2]] >> 7
        if m := re.fullmatch(r'LOP3.LUT (R\d+), (R\d+), 0x2, RZ, 0xfc, !PT', s):
            if m[2] in reg:
                reg[m[1]] = reg[m[2]] | 2
        if m := re.fullmatch(r'ISETP.(GT|NE)(?:.U32)?.AND P0, PT, (R\d+), (RZ|0x\w+), PT', s):
            if m[2] in reg:
                v = 0 if m[3] == 'RZ' else int(m[3], 16)
                cond = reg[m[2]] > v if m[1] == 'GT' else reg[m[2]] != v
        if 'BRA' in s:
            target, rem = divmod(int(s.split()[-1], 16), 16)
            need(rem == 0 and target != pc, 'branch address')
            if target < pc:
                edges.append((target, pc))
            else:
                need(s.split()[0] in ('@P0', '@!P0') and cond is not None, 'unsupported selector')
                taken, cond = cond != s.startswith('@!'), None
                if taken:
                    pc = target
                    continue
        pc += 1
    need(pc < len(ops) and len(edges) == 2, 'two loops followed by EXIT')
    return path, edges


def loops(ops, path, edges):
    (i, j), (p, q) = edges
    need(p < i < j < q and all(k in path for k in range(p, q+1)), 'nested straight-line loops')
    before = [ops[k] for k in path if k < i]
    hot = ops[i:j]
    # One increment per inner iteration. Match both compiler forms, from
    # zero to n or from -n to zero. The launch parameter n is at 0x390.
    nreg = {s.split()[1][:-1] for s in before if s.endswith('c[0x0][0x390]')}
    tests = [s for s in hot if 'ISETP' in s]
    need(len(tests) == 1, 'one trip test')
    m = re.fullmatch(r'(U?)ISETP.NE.U32.AND (U?P0), U?PT, (U?R\d+), (UR\d+|RZ), U?PT', tests[0])
    need(m and ops[j].startswith('BRA.U UP0,' if m[1] else '@P0 BRA '), 'counter predicate')
    it, limit = m[3], m[4]
    add = f'UIADD3 {it}, UPT, UPT, {it}, 0x1, URZ' if m[1] else f'IADD {it}, {it}, 0x1'
    need(hot.count(add) == 1 and hot.index(add) < hot.index(tests[0]), 'unit increment')
    if limit == 'RZ':
        neg = [s.split()[1][:-1] for s in before if any(s.endswith(f', -{r}, RZ') for r in nreg)
               and s.startswith('IADD ')]
        need(any(f'MOV {it}, {r}' in ops[p:i] or
                 (it == r and any(f'IADD {r}, -{arg}, RZ' in ops[p:i] for arg in nreg))
                 for r in neg), 'negative start')
    else:
        need(limit in nreg and f'{m[1]}MOV {it}, {m[1]}RZ' in ops[p:i], 'zero start')
    # The outer predicate starts true, is saved for the back edge and is
    # cleared at the end of each iteration. The second panel is 512 uint4s on.
    lut = [s for s in before + ops[j:q] if 'PLOP3.LUT' in s]
    if ops[q].startswith('BRA.U UP1,'):
        expected = ['UPLOP3.LUT UP0, UPT, UPT, UPT, UPT, 0x80, 0x8',
                    'UPLOP3.LUT UP1, UPT, UPT, UPT, UP0, 0x80, 0x8',
                    'UPLOP3.LUT UP0, UPT, UPT, UPT, UPT, 0x40, 0x4']
    else:
        need(ops[q].startswith('@P1 BRA '), 'panel branch')
        expected = ['PLOP3.LUT P0, PT, PT, PT, PT, 0x80, 0x8',
                    'PLOP3.LUT P1, PT, P0, PT, PT, 0x80, 0x8',
                    'PLOP3.LUT P0, PT, PT, PT, PT, 0x8, 0x80']
    need(lut == expected and lut[0] not in ops[p:i] and lut[1] in ops[p:i] and
         any(re.fullmatch(r'MOV.64 R\d+, 0x200', s) for s in ops[j:q]), 'panel loop')
    selected = Counter(ops[pc].split()[0] for pc in path)
    loop = Counter(s.split()[0] for s in hot)
    need(selected[IM] == loop[IM] and selected[DP] == loop[DP] and
         selected[ST] == sum(s.startswith(ST+' ') for s in ops[q+1:path[-1]]), 'work scope')
    return loop[IM], loop[DP], selected[ST]


def work(tag, ops):
    # One SASS IMMA is a full warp's 16 x 8 x 32 MACs. One SASS IDP.4A
    # contributes four byte MACs per lane. Stores are 32-bit scalar per lane.
    d = 0 if tag == 'eq' else int(tag[1:])
    columns = tag[0] in 'uv'
    parts = [8]*4 if not d or columns else [12, 20-d, 4+int(d >= 9), 4+int(d == 10)]
    groups = []
    for g, tiles in enumerate(parts):
        path, edges = route(ops, 128*g)
        need(route(ops, 128*g+127) == (path, edges), 'role boundaries')
        counts = loops(ops, path, edges)
        dots = 0
        if tag.startswith('d') and g >= 2:
            dots = tiles
        if tag.startswith('u'):
            dots = 2 + int((g == 1 and d >= 9) or (g == 3 and d == 10))
        need(counts == (tiles-dots, 32*dots, 4*tiles), f'{tag} role {g}: {counts}')
        groups.append(counts)
    im, dp, st = map(sum, zip(*groups))
    # Four warps of each role in each CTA. Two K32 panels per output.
    copies = 170*4
    words = copies*st*32
    need(words == 340*128*64, 'output volume')
    totals = {}
    for n in (1, 8192):
        a = copies*2*n*im
        b = copies*2*n*dp
        operations = 2*(a*16*8*32 + b*32*4)
        need(operations == words*64*n*2, 'matrix work')
        totals[n] = operations
    print(tag, 'roles (IMMA, IDP.4A, stores)', groups, 'words', words, 'ops', totals)


def audit(root, nv):
    spec = pinned(root/'r38/DV2-Frontier/images.json',
                  '92e6ef2a1a7afb466ee2238d12653c776ae80f79c9a91341799c0dc7f00fdcbd')
    for name, checksum in json.loads(spec)['tools'].items():
        pinned(nv/name, checksum)
    helper = root/'r38/DV2-Run/compile_nvrtc.py'
    pinned(helper, '012df55ec9b4d3bdc85140db407805dd4aa379c03d35405433be9e8b4ea838cf')
    compile_only = runpy.run_path(str(helper))['compile_only']
    table = json.loads((HERE/'build.json').read_bytes())
    need(set(TAGS) == table.keys(), 'image inventory')
    prior = os.environ['PATH']
    try:
        os.environ['PATH'] = str(nv) + os.pathsep + prior
        with os.add_dll_directory(str(nv)), tempfile.TemporaryDirectory(dir=HERE) as tmp:
            lib = ctypes.CDLL(str(nv/'nvrtc64_130_0.dll'), winmode=0x100|0x400|0x800)
            file = Path(tmp)/'offline.cubin'
            for tag in TAGS:
                src, rec = code(tag), {}
                blob, log = compile_only(lib, src, '-O3', record=rec)
                file.write_bytes(blob)
                text = subprocess.check_output([str(nv/'cuobjdump.exe'), '--dump-resource-usage',
                                                '--dump-sass', str(file)], timeout=45).decode('ascii')
                ops = disassembly(text, blob)
                receipt(src, blob, log, text, ops, rec, table[tag])
                work(tag, ops)
    finally:
        os.environ['PATH'] = prior


if __name__ == '__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode, 'use python -I -B')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('nvrtc', type=Path)
    args = parser.parse_args()
    audit(args.root.resolve(), args.nvrtc.resolve())
