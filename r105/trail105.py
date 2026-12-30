"""Recompute each C readback in a chain of different FP4 input panels."""
from pathlib import Path
import sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r104').is_dir() else HERE.parent/'release'
R104='f60085cf91413e4281de8f88ba9da5bb7389e43586442c0d23141d12dc941bab'
R97='965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb'
def seal(n,h):
    from hashlib import sha256
    def read(k,want):
        f=ROOT/n/k
        if Path(k).name!=k or not f.is_file() or f.is_symlink():raise ValueError('input')
        b=f.read_bytes()
        if sha256(b).hexdigest()!=want:raise ValueError('pin '+k)
        return b
    for s in read('SHA256SUMS',h).decode().splitlines():
        h,k=s.split('  ');read(k,h)
seal('r104',R104);seal('r97',R97)
sys.path[:0]=[str(HERE),str(ROOT/'r104'),str(ROOT/'r97')]
import verify104 as previous,labels104 as lab,design104 as design,plan97 as scales
from design104 import digest,need,enc,WORDS
BASE=['q0','xv32O3']
NEW=['carry','scalar']
MODULES=BASE+NEW
CHAINS=['c16','c24','c31','c32','c64','d32']
def steps(j,tag):
    need(CHAINS[j]==tag,'order')
    for k,(n,resume) in enumerate(design.chain(int(tag[1:]))):
        yield k,(3*j+5*k)%28,n,resume
def derive():
    import numpy as np
    v=lab.ROUTE['samples']
    # Across the four K32 positions each symbol has the same CPU answer.
    units=[]
    for x in v[:7]:
        _,short,_=lab.acquire(x)
        units.append((2*short.reshape(-1)).astype('<i4'))
    need(all(x['hashes'][2:]==v[i%7]['hashes'][2:] for i,x in enumerate(v)),'equivalent coordinates')
    out=[]
    for j,t in enumerate(CHAINS):
        a=np.zeros(WORDS,'<i4')
        done=0
        for k,i,n,r in steps(j,t):
            need(bool(r)==bool(k),'continue')
            done+=2*n
            a+=units[i%7]*(2*n)
            need(max(int(a.max()),-int(a.min()))<=done*208<2**24,'exact')
            fp=a.astype('<f4')*np.float32(.25)
            out.append([t,k,i,n,r,done,digest(memoryview(fp))])
        need(done==65536,'iteration count')
    need(len(out)==199,'mixed input results')
    return dict(rows=out,device_run=False,ops_credited=0,words=len(out)*WORDS)
if __name__=='__main__':
    need(sys.argv[1:] in [[],['--write']],'arguments')
    raw=enc(derive())+b'\n'
    f=HERE/'mixed105.json'
    if not f.exists() and len(sys.argv)==2:
        with f.open('xb') as w:w.write(raw)
    need(f.read_bytes()==raw,'mismatch')
    print('Mixed input',len(raw),digest(raw))