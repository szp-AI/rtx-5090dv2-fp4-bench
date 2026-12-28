"""Rebuild a 2x2x2x2 FP4 comparison. NVRTC only. No CUDA device context."""
from pathlib import Path
from itertools import product
import argparse
import ctypes as ct
import json
import os
import re
import subprocess
import sys
import tempfile

HOME=Path(__file__).resolve().parent
DEFAULT=HOME.parent/'validation-20261228'
Q='65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30'
O='6ee2a9d3573eda757ad2d01a3c148b1b690f45ae8cef15c7e3ec102a1723f649'
OR_SRC='c6a416dd5f950858c1082a4149c350319646151423c3f875c9da75188126a3b6'
BASELINE='qr34'
CANDIDATE='oc14'


def setup(folder):
    global fp,sha,need
    sys.path.insert(0,str(folder))
    import fp4_choices as fp
    sha,need=fp.sha,fp.need


def plans(release):
    primary,_,scanner,q=fp.setup(release)
    o=fp.fixed(release/'r38/g1/Or4x1s0O1.cu',OR_SRC).decode('ascii')
    need(primary['q0']['image']==Q,'R61 q0')
    pool={}
    for base,src in [('q',q),('o',o)]:
        lines=src.splitlines(keepends=True)
        idx=[j for j,line in enumerate(lines) if line.startswith('    op(')]
        need(len(idx)==16 and idx==list(range(idx[0],idx[0]+16)),'sites')
        sites={}
        for j in idx:
            p=re.fullmatch(r'    op\(acc\[(\d+)\],a\[0\]\[(\d+)\],b\[0\]\[(\d+)\],m\[(\d+)\],s,s\);\n',lines[j])
            need(p,'op pattern')
            dest,row,col,meta=map(int,p.groups())
            need(row==meta and dest==4*row+col and dest not in sites,'fragment')
            sites[dest]=lines[j]
        for order,opt,scale in product('rc','13','24'):
            seq=list(range(16)) if order=='r' else [4*r+c for c in range(4) for r in range(4)]
            body=''.join(lines[:idx[0]]+[sites[i] for i in seq]+lines[idx[-1]+1:])
            if scale=='2':
                body=fp.scale(body,'e8x2')
            pool[base+order+opt+scale]=(body,'-O'+opt)
    need(pool[BASELINE][0]==q and pool[CANDIDATE][0]==o,'source identity')
    return scanner,pool


def build(release,nv,select=None):
    scanner,pool=plans(release)
    only=scanner.setup(nv)
    prior=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(nv)+os.pathsep+prior
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as scratch:
            lib=ct.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for k in sorted(pool if select is None else select):
                src,opt=pool[k]
                rec={}
                blob,log=only(lib,src,opt,record=rec)
                need(sha(blob)==rec['cubin_sha256'] and sha(src.encode('ascii'))==rec['unit_sha256'],'compile binding')
                body=fp.code_section(blob)
                path=Path(scratch)/'checked.cubin'
                path.write_bytes(blob)
                text=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(path)],timeout=60).decode('ascii')
                loop,tail=scanner.inspect(text)
                need(tail['mma']==16 and loop['end']<tail['start'],'short cleanup loop')
                a,b=loop['start'],loop['end']
                ops=[s.strip() for h,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',text)
                     if a<=int(h,16)<=b and s.strip().startswith('OMMA.')]
                need(len(ops)==loop['mma']==256,'matrix work')
                need(not re.search(r'\bQMMA\.',text),'not K64')
                metric=lambda f:int(re.search(r'(\d+) '+f,log)[1])
                m=dict(tag=k,grid=510,nt=128,reg=metric('registers'),stack=metric('bytes stack frame'),
                      loads=metric('bytes spill loads'),stores=metric('bytes spill stores'),
                      image=sha(blob),ptx=rec['ptx_sha256'],source=sha(src.encode('ascii')),
                      text=sha(body),loop=sha(body[a:b+16]),mma=loop['mma'],loop_slots=loop['count'],
                      physical_destinations=len(loop['destinations']),tail_slots=tail['count'],
                      reuse_count=sum(s.count('.reuse') for s in ops),matrix_assembly=sha('\n'.join(ops).encode()))
                need(m['stack']==m['loads']==m['stores']==0,'spill')
                if k in (BASELINE,CANDIDATE):
                    need(m['image']==(Q if k==BASELINE else O),'historical binary')
                yield k,m,blob
    finally:
        os.environ['PATH']=prior


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    cli.add_argument('nvrtc',type=Path)
    cli.add_argument('--validation-dir',type=Path,default=DEFAULT)
    cli.add_argument('--record',type=Path)
    a=cli.parse_args()
    setup(a.validation_dir.resolve())
    rows={k:m for k,m,_ in build(a.release.resolve(),a.nvrtc.resolve())}
    need(len(rows)==16,'factor count')
    if a.record:
        with a.record.open('xb') as f:
            f.write((json.dumps(rows,sort_keys=True,indent=2)+'\n').encode('ascii'))
    else:
        need(rows==json.loads((HOME/'factorial.json').read_bytes()),'changed build')
    for k,m in rows.items():
        print(k,m['reg'],m['loop_slots'],m['reuse_count'],m['text'][:10],m['loop'][:10])
    print('Different code, loops, matrix listings:',
          [len({r[field] for r in rows.values()}) for field in ('text','loop','matrix_assembly')])


if __name__=='__main__':
    main()
