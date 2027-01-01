"""Cross-check the display-only censoring range by complete enumeration."""
from pathlib import Path
from itertools import product
from fractions import Fraction as F
import random,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import period_gaps as pg,test_side_pairs as controls
def inputs():
    for j in range(120):
        rng=random.Random(19234+j)
        nl=10+j%14;nh=10+(j*3)%17
        low=(284*10**12+j%7)*nl
        high=(284*10**12-2+j%4)*nh
        rates=[284*10**12+rng.randrange(-50,51)for _ in range(j%8)]
        if j%16==11:rates=[284*10**12]*len(rates);low=nl*rates[0];high=nh*rates[0]
        yield low,nl,high,nh,rates
def extreme(params):
    l,n,h,m,rates=params
    low=high=None;count=0
    for p in product(range(3),repeat=len(rates)):
        i=p.count(0);j=p.count(1)
        x=l+sum(t for t,g in zip(rates,p)if g==0)
        y=h+sum(t for t,g in zip(rates,p)if g==1)
        v=F(x,n+i)-F(y,m+j)
        if low is None or (v,i,j)<low:low=(v,i,j)
        if high is None or (-v,i,j)<high:high=(-v,i,j)
        count+=1
    def read(x):return [str(x.numerator),x.denominator]
    return dict(minimum=[read(low[0]),*low[1:]],maximum=[read(-high[0]),*high[1:]],observed=read(F(l,n)-F(h,m))),count
def test(pipe=False):
    emit=lambda v:print(json.dumps(v,separators=(',',':')))if pipe else None
    total=0
    for z in inputs():
        a,n=extreme(z);total+=n
        if a!=pg.gap(*z):raise AssertionError('exhaustive')
        emit([0,z,a])
    counts=0
    for packet in controls.controls():
        counts+=1
        args=packet['samples'],packet['status'],9,3,packet['expected']
        allowed=args[-1]['enough']
        live=pg.count(*args,allowed,True);skip=pg.count(*args,False,False)
        if skip['comparison'] or skip['eligible_deltas'] or skip['unused_deltas']:raise AssertionError('suppression')
        if (live['comparison'] is not None)!=allowed:raise AssertionError('eligibility')
        emit([1,packet,live,skip])
    return total,counts
if __name__=='__main__':
    if sys.argv[1:]==['--pipe']:test(True)
    else:print(test())
