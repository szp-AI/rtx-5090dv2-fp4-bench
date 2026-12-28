"""Offline NVRTC and linked SASS audit. No driver, linker service or GPU."""
import argparse
from collections import Counter
import ctypes
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from probe_acc import need, tools


def audit(sass,packed,planes):
    ins = {}
    for addr,line in re.findall(r'/\*([0-9a-fA-F]+)\*/\s+([^;\n]+);',sass):
        a=int(addr,16)
        need(a not in ins,'duplicate SASS address')
        ins[a]=line.strip()
    loops = [(int(line.split('0x')[-1],16),a) for a,line in ins.items()
             if line.startswith('BRA.U !UP0, 0x')]
    need(len(loops)==1,'expected a unique formal loop')
    begin,end=loops[0]
    body=[ins[pc] for pc in range(begin,end,16)]
    chunk=16*(1+planes)
    steps=65536//chunk
    need('UMOV UR4, URZ' in [line for pc,line in ins.items() if begin-64<=pc<begin],
         'initial counter')
    counters=[f'UISETP.GE.U32.AND UP0, UPT, UR4, {65536-chunk:#x}, UPT',
              f'UIADD3 UR5, UPT, UPT, UR4, {chunk:#x}, URZ','UMOV UR4, UR5']
    need([s for s in body if s.startswith('U')]==counters,'unexpected induction')
    suffix='F16' if packed else 'F32'
    op='QMMA.SP.16864.'+suffix+'.E2M1.E2M1'
    counts=Counter(line.split()[0] for line in body)
    need(counts[op]==8*chunk and counts['FADD']==16*(1+planes) and
         counts['HADD2.F32']==16*(1+planes)*packed,'loop opcode counts')
    need(not set(counts)-{op,'@!UPT','FADD','HADD2.F32','UISETP.GE.U32.AND',
                          'UIADD3','UMOV'},'unexpected instruction')
    need(all(s=='@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ'
             for s in body if s.startswith('@')),'unexpected predicate')
    need(sum('MMA.' in line for line in ins.values())==counts[op]+8*(1+planes),
         'layout path static sites')
    # Follow C/D links by base register. Trace operand tuples without
    # presuming that ptxas retained the lexical order across fragments.
    chains=[]
    order=[]
    active={}
    for line in body:
        if not line.startswith(op+' '):
            continue
        d,a,b,c,m,z=line.split(' ',1)[1].replace('.reuse','').split(', ')
        need(z=='0x0','selector')
        if c=='RZ':
            k=len(chains)
            chains.append([])
        else:
            k=active.pop(c)
        need(d not in active,'unexpected live destination')
        chains[k].append((a,b,m))
        order.append(k)
        if len(chains[k])<32:
            active[d]=k
    need(not active and len(chains)==4*(1+planes),'chain count')
    for seq in chains:
        width=1 if planes else 2
        need(len(seq)==32 and len(set(seq))==width and seq==seq[:width]*(32//width),
             'accumulator chain')
    need(len(set(t for seq in chains for t in seq))==8,'distinct operands')
    q=counts[op]*steps*1020*8
    need(q==4_278_190_080 and q*16384==70_093_866_270_720,'formal work')
    return dict(operations=q*16384,qmma=q,chunk_pairs=chunk,chunks=steps,
                loop_slots_including_branch=len(body)+1,loop_opcodes=dict(counts),
                chains=len(chains),chain_depth=32,
                adjacent_same_chain=sum(i==j for i,j in zip(order,order[1:])))


def build(compiler,lib,folder,packed,planes):
    prefix=f'#define PACKED {packed}\n#define PLANES {planes}\n'
    code=prefix+(HERE/'split.cu').read_text(encoding='ascii')
    m={}
    blob,log=compiler(lib,code,'-O3',record=m)
    need('0 bytes stack frame, 0 bytes spill stores, 0 bytes spill loads' in log,'spill')
    regs=int(re.search(r'(\d+) registers',log)[1])
    with tempfile.TemporaryDirectory() as t:
        path=Path(t)/'split.cubin'
        path.write_bytes(blob)
        dump=subprocess.check_output([folder/'cuobjdump.exe','--dump-sass',path],
                                     cwd=t,timeout=30).decode('ascii')
    result=audit(dump,packed,planes)
    return dict(packed=bool(packed),planes=bool(planes),registers=regs,spill_bytes=0,
                **m,**result)


def run(root,folder):
    compiler=tools(root,folder)
    previous=os.environ['PATH']
    try:
        os.environ['PATH']=str(folder)+os.pathsep+previous
        with os.add_dll_directory(str(folder)):
            lib=ctypes.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            rows=[build(compiler,lib,folder,p,h) for p in (0,1) for h in (0,1)]
    finally:
        os.environ['PATH']=previous
    return dict(device_run=False,arms=rows)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('release',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--check',type=Path)
    a=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
    doc=run(a.release.resolve(),a.folder.resolve())
    if a.check:
        need(doc==json.loads(a.check.read_bytes()),'changed build')
        print('Reproduced four split builds. No device execution.')
    else:
        print(json.dumps(doc,indent=2))
