"""Compiler-only SM120a sparse E2M1 probes. Never load a device or a CUBIN.

python -I -B probe_acc.py RELEASE TOOL_DIR [--check FROZEN_JSON]
Uses the SHA-pinned compiler and disassembler from the R38 offline procedure.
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
import subprocess
import tempfile

KINDS = {
    'k128_4': 'm16n8k128.row.col.kind::mxf4nvf4.block_scale.scale_vec::4X',
    'k128_2': 'm16n8k128.row.col.kind::mxf4.block_scale.scale_vec::2X',
    'k64_1': 'm16n8k64.row.col.kind::mxf8f6f4.block_scale.scale_vec::1X',
    'k64_plain': 'm16n8k64.row.col.kind::f8f6f4',
}
TYPES = ('f32','f16','bf16')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def pinned(path, digest):
    b = path.read_bytes()
    need(not path.is_symlink() and sha256(b).hexdigest()==digest, 'offline source mismatch')
    return b


def source(kind, d, c):
    # Unrelated input/output registers. A half fragment uses two packed
    # 32-bit registers, a float fragment four individual float registers.
    def fmt(t):
        return ('float',4,'f') if t=='f32' else ('unsigned',2,'r')
    dt,nd,dd = fmt(d)
    ct,nc,cc = fmt(c)
    scaled = kind != 'k64_plain'
    head = 'mma.sp::ordered_metadata.sync.aligned.'+KINDS[kind]+'.'+d+'.e2m1.e2m1.'+c
    def vec(i,k):
        return '{'+','.join('%'+str(j) for j in range(i,i+k))+'}'
    expr = ','.join((vec(0,nd),vec(nd,4),vec(nd+4,4),vec(nd+8,nc),f'%{nd+8+nc}','0'))
    args = [f'"r"(x[{i}])' for i in range(8)] + [f'"{cc}"(c[{i}])' for i in range(nc)] + ['"r"(x[8])']
    if scaled:
        head += '.ue8m0'
        expr += ',%'+str(nd+9+nc)+',{0,0},%'+str(nd+10+nc)+',{0,0}'
        args += ['"r"(x[9])','"r"(x[10])']
    dest = ','.join(f'"={dd}"(d[{i}])' for i in range(nd))
    return f'''extern "C" __global__ void probe(const unsigned* x,const {ct}* c,{dt}* y){{
    unsigned id=threadIdx.x;
    x+=11*id; c+={nc}*id; y+={nd}*id;
    {dt} d[{nd}];
    asm volatile("{head} {expr};" : {dest} : {','.join(args)});
    #pragma unroll
    for(int i=0;i<{nd};++i)y[i]=d[i];
}}
'''


def tools(root, folder):
    wrapper = root/'r38/DV2-Run/compile_nvrtc.py'
    pinned(wrapper,'012df55ec9b4d3bdc85140db407805dd4aa379c03d35405433be9e8b4ea838cf')
    manifest = pinned(root/'r38/DV2-Frontier/images.json',
        '92e6ef2a1a7afb466ee2238d12653c776ae80f79c9a91341799c0dc7f00fdcbd')
    for name,digest in json.loads(manifest)['tools'].items():
        pinned(folder/name,digest)
    return runpy.run_path(str(wrapper))['compile_only']


def decode(blob, log, folder):
    with tempfile.TemporaryDirectory() as t:
        path = Path(t)/'probe.cubin'
        path.write_bytes(blob)
        s = subprocess.check_output([folder/'cuobjdump.exe','--dump-sass',path],
                                    cwd=t,timeout=30).decode('ascii')
    names = re.findall(r'/\*[0-9A-Fa-f]+\*/\s+([OQH]MMA\.[^\s;]+)',s)
    need(names,'no MMA in code')
    return dict(mma=names,registers=int(re.search(r'(\d+) registers',log)[1]))


def test(compiler, lib, folder, kind, d, c, verbose):
    code = source(kind,d,c)
    record = dict(kind=kind,d=d,c=c,source=sha256(code.encode()).hexdigest())
    m = {}
    try:
        blob,log = compiler(lib,code,'-O3',record=m)
    except RuntimeError as exc:
        log = str(exc)
        if verbose:
            print(kind,d,c,' '.join(x for x in log.splitlines() if 'error' in x.lower())[:175],
                  file=__import__('sys').stderr)
        need('ptxas' in log.lower() and 'error' in log.lower() and 'mma' in log.lower(),
             'unexpected compile error')
        record['accepted'] = False
    else:
        record.update(accepted=True,cubin=m['cubin_sha256'],ptx=m['ptx_sha256'],
                      **decode(blob,log,folder))
    return record


def run(root,folder,verbose=False):
    compiler = tools(root,folder)
    previous = os.environ['PATH']
    try:
        os.environ['PATH'] = str(folder)+os.pathsep+previous
        with os.add_dll_directory(str(folder)):
            lib = ctypes.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            cases = list(product(KINDS,TYPES,TYPES))
            rows = [test(compiler,lib,folder,*key,verbose) for key in cases]
            need(all(row['accepted'] for row in rows if row['c']==row['d']=='f32'),'positive controls')
            return dict(device_run=False,target='sm_120a',probes=rows)
    finally:
        os.environ['PATH'] = previous


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('release',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--verbose',action='store_true')
    p.add_argument('--check',type=Path)
    a = p.parse_args()
    doc = run(a.release.resolve(),a.folder.resolve(),a.verbose)
    if a.check:
        need(doc==json.loads(a.check.read_bytes()),'frozen compilation mismatch')
        print('Reproduced',len(doc['probes']),'signature checks. No device.')
    else:
        print(json.dumps(doc,indent=2))
