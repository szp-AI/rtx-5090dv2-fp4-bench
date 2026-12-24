"""Compile identical K780 PL units to virtual PTX without a CUBIN. CPU-only."""
from pathlib import Path
import os,ctypes as C,argparse,json,hashlib
from collections import Counter
import k780_pipeline as p

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('src',type=Path)
    a.add_argument('nvrtc',type=Path)
    a.add_argument('out',type=Path)
    a.add_argument('--rounds',type=int,default=24)
    args=a.parse_args()
    b=args.src.read_bytes().replace(b'\r\n',b'\n')
    if hashlib.sha256(b).hexdigest()!=p.SOURCE_SHA256 or args.rounds<1 or args.out.exists():
        a.error('Check source revision, positive rounds and fresh output file')
    units={pl:p.isolate(p.transform(b.decode(),3,True,pl),'write') for pl in (0,1,3,10,12,13,14,30,33)}
    dll=args.nvrtc.resolve(strict=True)
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ['PATH']
    handle=os.add_dll_directory(str(dll.parent)) if os.name=='nt' else None
    lib=C.CDLL(str(dll))
    log=[]
    for i in range(args.rounds):
        for pl,unit in units.items():
            row={'pl':pl,'iteration':i}
            p.compile_only(lib,unit,record=row,ptx_only=True)
            log.append(row)
        print('completed',i+1,flush=True)
    for pl in units:
        print(pl,Counter(x['ptx_sha256'][:8] for x in log if x['pl']==pl))
    with args.out.open('x',encoding='ascii') as f:
        json.dump(dict(nvrtc_sha256=hashlib.sha256(dll.read_bytes()).hexdigest(),rows=log),f,indent=1)
if __name__=='__main__':main()
