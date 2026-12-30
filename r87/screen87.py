"""Floating-point design search. The selected coefficient checks are rational."""
import sys,os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
from itertools import permutations
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from proof87 import ROOT,ORDER,need,enc
def screen(layout):
    a=(np.arange(8)[:,None]+layout)%8
    cur=np.eye(8)[a[:,2:].ravel()]
    pair=(a[:,:-2]*8+a[:,1:-1]).ravel()
    _,idx=np.unique(pair,return_inverse=True)
    m=np.column_stack([np.repeat(np.eye(8),6,axis=0),np.tile(np.eye(6),(8,1)),np.eye(len(_))[idx]])
    allcols=np.column_stack([m,cur])
    u,s,_=np.linalg.svd(allcols,full_matrices=False)
    total=int((s>1e-8).sum())
    coeff=cur-m @ np.linalg.lstsq(m,cur,rcond=1e-10)[0]
    info=np.linalg.eigvalsh(coeff.T @ coeff)
    if info[1]<1e-7:return 0,None
    h=(u[:,:total]**2).sum(1)
    if h.max()>1-1e-8:return 1,None
    w=np.linalg.pinv(coeff,rcond=1e-10)
    rows=w[None,:,:]-w[:,None,:]
    var=float(np.max(np.sum(rows*rows,axis=-1)))
    peak=float(np.max(abs(rows)))
    mass=float(np.max(abs(rows).sum(axis=-1)))
    num=lambda z:round(z*10**10)
    return 2,dict(digits=[num(z) for z in (var,peak,mass)],rank=total,layout=list(layout))
def run():
    kinds=[0,0,0];items=[]
    for p in permutations(range(1,8)):
        k,item=screen((0,)+p)
        kinds[k]+=1
        if item:items.append(item)
    results=sorted(items,key=lambda v:(v['digits'],v['layout']))
    need(sum(kinds)==5040 and results[0]['layout']==list(ORDER),'selected design')
    first=results[0]['digits'][0]
    return dict(total=sum(kinds),unidentified=kinds[0],leverage_one=kinds[1],kept=kinds[2],
        scaled_by=10**10,variance_ties=sum(v['digits'][0]==first for v in results),
        next_variance=min(v['digits'][0] for v in results if v['digits'][0]>first),winner=results[0])
if __name__=='__main__':
    result=run();path=ROOT/'screen87.json'
    data=enc(result)+b'\n'
    if sys.argv[1:]==['--create']:
        with path.open('xb') as r:r.write(data)
    else:need(sys.argv[1:]==['--verify'],'mode')
    need(data==path.read_bytes(),'screen')
    print(result)
