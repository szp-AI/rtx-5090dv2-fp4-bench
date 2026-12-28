"""Rebuild the six historical R38 FP4 bodies. Check B.register reuse two ways."""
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


def need(ok,why):
    if not ok:
        raise ValueError(why)


def pin(file,h):
    b=file.read_bytes()
    need(sha256(b).hexdigest()==h,file.name)
    return b


def loop(dump,blob):
    pattern=r'/\*([0-9a-f]+)\*/\s+([^;\n]+);\s*/\* 0x([0-9a-f]{16}) \*/\s*/\* 0x([0-9a-f]{16}) \*/'
    stream=[]
    backs=[]
    for pc,asm,lo,hi in re.findall(pattern,dump):
        i=len(stream)
        need(16*i==int(pc,16),'instruction numbering')
        asm=asm.strip()
        stream.append((asm,struct.pack('<QQ',int(lo,16),int(hi,16))))
        m=re.search(r'\bBRA 0x([0-9a-f]+)$',asm)
        if m and int(m[1],16)<16*i:
            a,r=divmod(int(m[1],16),16)
            need(not r,'alignment')
            backs.append(stream[a:])
    need(b''.join(b for _,b in stream) in blob and len(backs)==1,'loop')
    return backs[0]


def inspect(seq,h):
    # For the frozen UE4M3 bodies only. Test the bit against both the
    # disassembly and physical adjacency without filtering intervening ops.
    fields=[]
    sites={}
    for slot,(op,b) in enumerate(seq):
        if not op.startswith('OMMA.'):
            continue
        need(op.startswith('OMMA.SF.SP.168128.F32.E2M1.E2M1.UE4M3.4X '),'K128')
        a=op.split(' ',1)[1].split(', ')
        d,x,y,c,m,s=[int(v.split('.')[0][1:]) for v in a[:6]]
        rb=a[2].endswith('.reuse')
        rs=a[5].endswith('.reuse')
        need((d,x,y,c,m,s)==(b[2],b[3],b[4],b[8],b[5],(b[6]>>4)|((b[7]&15)<<4)),'registers')
        need(d==c and b[15]==8*rb and b[6]&8==8*rs,'encoding')
        sites[slot]=y
        fields.append((slot,d,x,y,rb,rs))
    need(len(fields)==32 and sum(r[-1] for r in fields)==29,'instructions')
    need(len({r[2] for r in fields})==2*h and len(set(sites.values()))==2*(16//h),'shape')
    need(all(rb==(sites.get(j+1)==y) for j,_,_,y,rb,_ in fields),'B adjacency')
    dest=[v[1] for v in fields]
    need(len(set(dest))==16 and set(Counter(dest).values())=={2},'destinations')
    gap=Counter(j-i for i,x in enumerate(dest) for j,y in enumerate(dest) if j>i and x==y)
    return len(seq),sum(r[-2] for r in fields),dict(sorted(gap.items()))


def run(release,nv):
    old=release/'r38/DV2-Next'
    doc=json.loads(pin(old/'build2.json','b38426da54e1fbd5636ab1b76318562dc2afcd539207b78da2ce4453d9e6877b'))
    for group,folder in [('tools',nv),('files',old)]:
        for name,h in doc[group].items():
            pin(folder/name,h)
    path=old.parent/'DV2-Run/compile_nvrtc.py'
    pin(path,doc['helper'])
    compile_only=runpy.run_path(str(path))['compile_only']
    render=runpy.run_path(str(old/'prepare.py'))['render']
    env=os.environ['PATH']
    try:
        os.environ['PATH']=str(nv)+os.pathsep+env
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as scratch:
            lib=ctypes.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            path=Path(scratch)/'old.cubin'
            for h in (2,4,8):
                stats=[]
                for order in ('rows','snake'):
                    name=order+str(h)
                    ref=doc['records'][name]
                    src,m=render(name)
                    blob,_=compile_only(lib,src,'-O3',record=m)
                    need(all(m[k]==ref[k] for k in ('unit_sha256','ptx_sha256','cubin_sha256'))
                         and sha256(blob).hexdigest()==ref['cubin_sha256'],'historical identity')
                    path.write_bytes(blob)
                    dump=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(path)],timeout=45).decode('ascii')
                    stats.append(inspect(loop(dump,blob),h))
                    print(name,'slots, B.reuse, destination gaps',stats[-1])
                (a,b,c),(d,e,f)=stats
                need(a==d and c==f and b>e==0,'within-shape comparison')
    finally:
        os.environ['PATH']=env


if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('release',type=Path)
    p.add_argument('nvrtc',type=Path)
    a=p.parse_args()
    run(a.release.resolve(),a.nvrtc.resolve())
