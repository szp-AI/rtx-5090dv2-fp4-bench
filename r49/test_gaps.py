"""Cross-check exact gap boundaries including ties, overlap clipping and degenerate cases."""
from pathlib import Path
import random,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit_gaps import all_gaps,returns,erase
checks=0
def equal(x,y):
    global checks
    if x!=y:raise AssertionError((x,y))
    checks+=1
def bad(f,*args):
    global checks
    try:f(*args)
    except ValueError:
        checks+=1
        return
    raise AssertionError('unexpected success')
equal(all_gaps([[0,8,16],[0,16]],8),(0,16,[(0,8),(8,16)],0))
equal(all_gaps([[0,10,20],[5,15]],5),(5,15,[(5,10),(10,15)],0))
equal(all_gaps([[0,10,20],[5,15]],6),(5,15,[],5))
equal(all_gaps([[0,6,11,20],[3,6,11,15]],5),(3,15,[(6,11)],4))
equal(all_gaps([[0,6,11,20],[3,6,11,15]],4),(3,15,[(6,11),(11,15)],3))
equal(all_gaps([[0,6,11,20],[3,6,11,15]],3),(3,15,[(3,6),(6,11),(11,15)],0))
equal(returns([[0,7,18],[0,8,18],[0,9,18]],0,7,1),
      dict(left_ns=0,right_ns=7,width_ns=7,within_median=2,median_ns=1,p95_ns=2,p99_ns=2,max_ns=2))
bad(all_gaps,[[0,2],[2,10]],1)
bad(all_gaps,[[0,2],[3,10]],1)
bad(all_gaps,[[0,2,2],[0,10]],1)
bad(all_gaps,[[0,7,5],[0,10]],1)
bad(all_gaps,[[0,7],[0,6]],0)
bad(all_gaps,[],1)
bad(returns,[[0,5,10],[0,8,10]],0,8,1)
bad(erase,[[[0,5,10]]],[(0,5)])
bad(erase,[[[0,4,10]]],[(2,8)])
equal(erase([[[0,3,10],[0,8,10]]],[(3,8)]),[[[0,3,5],[0,3,5]]])
rng=random.Random(8409)
for _ in range(512):
    seq=[sorted(rng.sample(range(1,10),1)+rng.sample(range(10,80),rng.randrange(8))+rng.sample(range(80,91),1))
         for j in range(rng.randrange(1,11))]
    q=rng.randrange(1,18)
    x=max(v[0] for v in seq);y=min(v[-1] for v in seq)
    a=x;full=[];other=0
    for t in range(x+1,y+1):
        if not any(t in v for v in seq):continue
        if t-a>=q:full.append((a,t))
        else:other=max(other,t-a)
        a=t
    equal(all_gaps(seq,q),(x,y,full,other))
print('PASS',checks)
