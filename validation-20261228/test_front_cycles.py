"""Endpoint ties, valid timestamps and robust rank bounds. Offline only."""
from pathlib import Path
import sys,copy,itertools
sys.path.insert(0,str(Path(__file__).resolve().parent))
import front_cycles as f
def verify():
    data=f.read(f.FILE);r=f.verify(data);hits=0
    # Compare an interval candidate rule against all choices of integer
    # endpoints on a tiny 32 ns grid. An equality can be a tie for first.
    cases=0
    options=[(x,y) for x in range(1,5)for y in range(x,5)]
    for pairs in itertools.product(options,repeat=3):
        pts=[(0,0,x*32,y*32,0,1,20+i,22+i)for i,(x,y) in enumerate(pairs)]
        indices=set()
        for assign in itertools.product(*(range(x,y+1) for x,y in pairs)):
            indices.update(i for i,s in enumerate(assign)if s==min(assign))
        n,cols,end=f.bounds(pts)
        f.need(n==len(indices) and end==min(y*32 for x,y in pairs),'ties')
        f.need(cols[2]==19+min(indices) and cols[3]==22+max(indices),'candidate extents')
        cases+=1
    u,v,m,n,d=r['inequality']
    for delta,can in [(0,False),(50000,False),(d,False),(d+1,True)]:
        f.need(((u-2*delta)*(n-2*delta)<=(m+2*delta)*(v+2*delta))==can,'inequality sensitivity')
    for prop in ['first','following','candidate','entry','range','index','normal','wall','ranks']:
        q=copy.deepcopy(data)
        z=next(t for t in q['groups']['t2']if t['wall']==139817500)
        if prop=='ranks':z[prop][10]=1
        elif prop=='range':z[prop][1]=0
        elif prop=='entry':z[prop]=z['first']
        else:z[prop]=0
        try:f.verify(q)
        except ValueError:hits+=1
        else:raise AssertionError(prop)
    for pos in range(8):
        x=[0,32,128,160,0,1,98,100];x[pos]=-1 if pos<4 else -2
        try:f.bounds([x])
        except ValueError:hits+=1
        else:raise AssertionError(pos)
    f.need(cases==1000 and hits==17,'scope')
    return cases,hits
if __name__=='__main__':print('Earliest exit tests',verify())
