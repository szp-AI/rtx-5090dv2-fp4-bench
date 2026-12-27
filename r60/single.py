"""Fresh 510-tile FP4 candidates. Compiler use only, never launch a grid here."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from four60 import *
def small(w,un,seq):
    src=four(w,48//w,un,'paired',seq)
    changes=[('gridDim.x!='+str(2040*16//w),'gridDim.x!='+str(510*16//w)),
        ('n!=8192','n!=32768'),('k<16384u','k<65536u')]
    for old,new in changes:
        need(src.count(old)==1,'source template')
        src=src.replace(old,new)
    return src
def cases():
    return [[w,un,seq] for w in (4,8,16) for un in (32,64,128) for seq in ('0132','0213','0123','0321')]
def build(folder,plan):
    only=setup(folder)
    env=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)):
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for item in plan:
                src=small(*item)
                m=compile_one(only,lib,folder,src,'-O3')
                yield dict(case=item,**m)
    finally:os.environ['PATH']=env
if __name__=='__main__':
    records=list(build(Path(sys.argv[1]).resolve(),cases()))
    path=Path(sys.argv[2])
    text=''.join(json.dumps(r,separators=(',',':'))+'\n' for r in records).encode()
    if path.exists():need(path.read_bytes()==text,'match')
    else:
        with path.open('xb') as f:f.write(text)
    print(len(records),'compile-only checks, zero device launches')
