"""Two compile-only branch controls. Run python -I -B branch_control.py ROOT NVRTC.

Compare the published column kernels with two single-site, equivalent rewrites.
The compiler log adds both static load sites. Each selected path executes only
one of them, after the panel loop. These are not measured traffic or timings.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from crosscheck import code, digest, disassembly, loops, need, pinned, receipt, route, IM, DP

CHANGES = {
    'u9': ('if(g!=1) column<2>(t,out,col,l,n);\n        else column<3>(t,out,col,l,n);',
           'if(g==1) column<3>(t,out,col,l,n);\n        else column<2>(t,out,col,l,n);'),
    'u10': ('(g==1 || g==3)', 'g%2==1'),
}
EXPECTED = {
    'u9': '1228efa268f6ec11881ffcee94ad65d5edf1c4e0ff0ac29686b23c27e15ad017',
    'u10': '21c655b9d84d55d22a2e97aa8f42aeeea88c82665f0977250491f07cdc5a2e18',
}


def variants(tag):
    src = code(tag)
    old, new = CHANGES[tag]
    need(src.count(old) == 1 and new not in src, 'single source change')
    alt = src.replace(old, new)
    need(alt.replace(new, old) == src, 'reversible edit')
    return src, alt


def parity_path(ops, tid):
    # The u10 rewrite tests threadIdx.x bit 7 directly. Its mask selects
    # odd g because the group is threadIdx.x // 128 for this launch.
    load, = (j for j, s in enumerate(ops) if s == 'S2R R125, SR_TID.X')
    test, = (j for j, s in enumerate(ops) if s == 'LOP3.LUT P0, RZ, R125, 0x80, RZ, 0xc0, !PT')
    branch = next(j for j in range(test+1, len(ops)) if 'BRA' in ops[j])
    need(load < test and ops[branch].startswith('@!P0 BRA ') and
         not any('P0' in s for s in ops[test+1:branch]), 'parity predicate')
    target = int(ops[branch].split()[-1], 16)//16
    start = branch+1 if tid & 128 else target
    end = ops.index('EXIT', start)
    path = list(range(branch+1)) + list(range(start, end+1))
    edges = [(int(ops[j].split()[-1], 16)//16, j) for j in range(start, end) if 'BRA' in ops[j]]
    need(len(edges) == 2, 'parity loops')
    return path, edges


def roles(tag, modified, ops, sites):
    select = parity_path if tag == 'u10' and modified else route
    groups = []
    for g in range(4):
        if tag == 'u9':
            a, b = (2 if g != 1 else 3), (3 if g == 1 else 2)
        else:
            a, b = (3 if g in (1, 3) else 2), (3 if g % 2 == 1 else 2)
        need(a == b, 'different source roles')
        path, edges = select(ops, g*128)
        need(select(ops, g*128+127) == (path, edges), 'role boundaries')
        actual = loops(ops, path, edges)
        need(actual == (8-a, 32*a, 32), 'different SASS roles')
        groups.append(actual)
        if modified:
            store, load = [j for j in sites if j in path]
            start, end = edges[1]
            need(store < start < end < load and ops[store].startswith('STL.64 ') and
                 ops[load].startswith('LDL.LU.64 '), 'local memory inside panel loop')
    return groups


def inspect(tag, modified, src, blob, rec, log, text, reference):
    ops = disassembly(text, blob)
    if not modified:
        receipt(src, blob, log, text, ops, rec, reference)
    else:
        need(digest(blob) == EXPECTED[tag], 'changed control binary')
    frame, stores, loads = map(int, re.search(
        r'(\d+) bytes stack frame, (\d+) bytes spill stores, (\d+) bytes spill loads', log).groups())
    reg = int(re.search(r'Used (\d+) registers', log)[1])
    need((reg, frame, stores, loads) == ((128, 8, 8, 16) if modified else (128, 0, 0, 0)),
         'compiler log')
    usage, = re.findall(r'Function orbit:\s*(REG:[^\r\n]+)', text)
    need(usage.startswith(f'REG:{reg} STACK:{frame} SHARED:0 LOCAL:0 '), 'resource mismatch')
    sites = {j: s for j, s in enumerate(ops) if re.search(r'\b(?:STL|LDL)\b', s)}
    need([s.split()[0] for s in sites.values()] ==
         (['STL.64', 'LDL.LU.64', 'LDL.LU.64'] if modified else []), 'local opcodes')
    count = lambda op: sum(s.startswith(op+' ') for s in ops)
    need((count(IM), count(DP)) == (reference['imma'], reference['dp4a']) == (11, 160),
         'static SASS mix')
    return dict(source_sha256=digest(src.encode('ascii')), ptx_sha256=rec['ptx_sha256'],
                cubin_sha256=digest(blob), reg=reg, stack=frame, loads=loads, stores=stores,
                cuobjdump=usage, static_imma=count(IM), static_idp4a=count(DP),
                memory_sites={hex(j*16): s for j, s in sites.items()},
                per_group_imma_idp4a_stg=roles(tag, modified, ops, sites))


def audit(root, nv):
    table = json.loads(pinned(HERE/'build.json',
                              '6113d9403066fa21ffb169860273150a7b1290b7370e86a0b37227be8188eb1d'))
    spec = pinned(root/'r38/DV2-Frontier/images.json',
                  '92e6ef2a1a7afb466ee2238d12653c776ae80f79c9a91341799c0dc7f00fdcbd')
    for name, checksum in json.loads(spec)['tools'].items():
        pinned(nv/name, checksum)
    helper = root/'r38/DV2-Run/compile_nvrtc.py'
    pinned(helper, '012df55ec9b4d3bdc85140db407805dd4aa379c03d35405433be9e8b4ea838cf')
    compile_only = runpy.run_path(str(helper))['compile_only']
    env, result = os.environ['PATH'], {}
    try:
        os.environ['PATH'] = str(nv) + os.pathsep + env
        with os.add_dll_directory(str(nv)), tempfile.TemporaryDirectory(dir=HERE) as tmp:
            lib = ctypes.CDLL(str(nv/'nvrtc64_130_0.dll'), winmode=0x100|0x400|0x800)
            path = Path(tmp)/'control.cubin'
            for tag in CHANGES:
                result[tag] = {}
                for label, src in zip(('published', 'rewrite'), variants(tag), strict=True):
                    rec = {}
                    blob, log = compile_only(lib, src, '-O3', record=rec)
                    need('-no-cache' in rec['options'], 'compiler cache')
                    path.write_bytes(blob)
                    text = subprocess.check_output([str(nv/'cuobjdump.exe'), '--dump-resource-usage',
                                                    '--dump-sass', str(path)], timeout=45).decode('ascii')
                    result[tag][label] = inspect(tag, label == 'rewrite', src, blob, rec, log,
                                                 text, table[tag])
    finally:
        os.environ['PATH'] = env
    return dict(cpu_only=True, comparisons=result,
                note='Each rewritten path has one 64-bit store before both loops and one 64-bit load after.')


if __name__ == '__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode, 'use python -I -B')
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    cli.add_argument('nvrtc', type=Path)
    args = cli.parse_args()
    print(json.dumps(audit(args.root.resolve(), args.nvrtc.resolve()), indent=2))
