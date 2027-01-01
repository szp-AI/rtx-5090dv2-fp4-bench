"""Feasibility of the R117 target counts jointly with the R78 invalid-name union."""
from pathlib import Path
import hashlib,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r117').is_dir() else HERE.parent/'release'
SEAL='ae72420fac6bd2a277e9f3b2aa0056f56b76d31978c3e7fc1e51e8897a81ff63'
def need(x,s):
    if not x:raise ValueError(s)
def check():
    root=ROOT/'r117'
    man=root/'SHA256SUMS'
    need(not root.is_symlink() and not man.is_symlink() and
        hashlib.sha256(man.read_bytes()).hexdigest()==SEAL,'R117 manifest')
    for line in man.read_text(encoding='ascii').splitlines():
        h,f=line.split('  ')
        need(Path(f).name==f and not (root/f).is_symlink() and
            hashlib.sha256((root/f).read_bytes()).hexdigest()==h,'R117 source')
check()
sys.path.insert(0,str(ROOT/'r117'))
import engine117 as engine,epoch117 as epoch
need(Path(engine.__file__).resolve()==ROOT/'r117/engine117.py' and
     Path(epoch.__file__).resolve()==ROOT/'r117/epoch117.py','source path')
def bounds(row,q):
    # The caller has already checked R117 shapes, occupancy and the joined name counts.
    a,b,x,y,i,j=row
    n=q[8]
    left,right,shared=a-x,b-y,i-j
    lo=max(shared,left,right,left+right-shared)
    hi=n-max(j,x+y-i)
    return lo,hi
def review(rows,queries):
    z=engine.review(rows,queries)
    for row,q in zip(rows,queries,strict=True):
        lo,hi=bounds(row,q)
        need(lo<=q[9]<=hi,'inconsistent invalid-name union')
    return z
def audit(info,doc):
    z=epoch.audit(info,doc)
    need(z==review(info['observations'],doc['paired_queries']),'scope counts')
    return z
def gate(blob,meta,unpack):
    # This supplements the original stage validator, including its integrity and time checks.
    return audit(unpack(meta)['board'],unpack(blob))
