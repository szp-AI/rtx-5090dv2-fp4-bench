"""Optional reproduction of the fixed timing fixture search.

The published fixture and desk checks do not require either numerical package.
Solver tie breaking may change the feasible point, so record the actual digest.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fault91 import plan,score,sha,enc,need,FIXED
def search():
    import numpy as np
    import highspy as hs
    a=hs.Highs()
    for key,v in [('threads',1),('output_flag',False),('parallel','off'),('time_limit',40.0)]:
        need(a.setOptionValue(key,v)==hs.HighsStatus.kOk,'option')
    runs=[plan(k) for k in ['forward','reverse','paired','swap3']]
    keys=sorted(set(q['past'] for r in runs for q in r))
    ids={k:j for j,k in enumerate(keys)}
    count=len(keys)
    need(count==1055,'distinct histories')
    lower=[];upper=[];cols=[];vals=[];offsets=[]
    def insert(positions,w,lo,hi=hs.kHighsInf):
        d={}
        for p,x in zip(positions,w,strict=True):
            i=ids[p['past']]
            d[i]=d.get(i,0)+x
        if not any(abs(x)>1e-11 for x in d.values()):
            need(lo<=0<=hi,'inconsistent')
            return
        offsets.append(len(cols));lower.append(lo);upper.append(hi)
        for i,x in d.items():
            if abs(x)>1e-11:cols.append(i);vals.append(x)
    # Force the observed differences of the three-history confirmation
    # to be identical to an additive 0.700 ms speedup on label 7.
    for r in range(0,1152,8):
        u,v=r+1,r+5
        z=1.4*(int(runs[0][v]['label']==7)-int(runs[0][u]['label']==7))
        insert([runs[0][u],runs[3][u],runs[0][v],runs[3][v]],[1,-1,-1,1],z,z)
    W=np.array(score.W,float)/score.D
    for seq in runs[:3]:
        for i in range(0,1152,64):
            group=seq[i:i+64];arm=[p for p in group if p['label']==7]
            insert(arm,[-1/8]*8,.28)
            ring=[p['label'] for p in group[::8]]
            for b in [0,1]:
                base=[p for p in group if p['label']==b]
                insert(base+arm,[1/8]*8+[-1/8]*8,.74)
                insert([p for p in group if p['column']>=2],W[ring.index(b)]-W[ring.index(7)],.71)
    need(a.addVars(count,np.full(count,-.7),np.full(count,.7))==hs.HighsStatus.kOk,'bounds')
    status=a.addRows(len(lower),np.array(lower),np.array(upper),len(cols),np.array(offsets,np.int32),np.array(cols,np.int32),np.array(vals))
    need(status==hs.HighsStatus.kOk,'constraints')
    a.run()
    need(a.getModelStatus()==hs.HighsModelStatus.kOptimal,'feasible')
    x=np.array(a.getSolution().col_value)
    need(np.max(np.abs(np.abs(x)-.7))<1e-9,'solver returned a different feasible table')
    p=[512*t+64*u+8*v+w for (t,u,v,w),f in zip(keys,x,strict=True) if f>0]
    d=dict(schema='synthetic_4',positive=p,default=-1,target=7,depth=4,nominal_ns=30500000,device=False)
    print('Solver',a.version(),'table digest',sha(enc(d)+b'\n'))
    need(sha(enc(d)+b'\n')==FIXED,'tie breaking')
if __name__=='__main__':search()
