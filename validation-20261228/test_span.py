"""Directly enumerate small second intervals and compare with receipt endpoints."""
from pathlib import Path
import sys,json,random,unittest,itertools
sys.path.insert(0,str(Path(__file__).resolve().parent))
import prl_span as p

def direct(t,s,w):
    counts=[sum(v<=i for v in t) for i in range(s+1)]
    best=0;all_rows={}
    for length in range(1,s+1):
        h=[counts[i+length]-counts[i] for i in range(s-length+1)]
        hits=sum(x*(2**53)>=400*10**12*length for x in h)
        if hits:best=length
        all_rows[length]=[length,-(-(length*400*10**12)//(2**53)),len(h),hits,max(h)]
    return dict(credits=len(t),seconds=s,longest=best,
        rows=[row for k,row in all_rows.items() if k in w or k in (best,best+1)])

def cases():
    rng=random.Random(4003352)
    for s in range(1,35):
        for t in [[],[1],[s],[1,s],[1,1,s,s],[max(1,s//2)]]:
            yield t,s
    for s in (22,23,45,46,67,68,90,91,112,113,135,136,157,158,180,181):
        for k in range(1,9):
            yield [1]*(k//2)+[s]*(k-k//2),s
            yield [s]*k,s
    for _ in range(200):
        s=rng.randint(30,192)
        yield sorted(rng.randrange(1,s+1) for _ in range(rng.randrange(0,14))),s
def checks():
    for t,s in cases():
        w=[1,11,22,23,44,45,46,s]
        r=direct(t,s,w)
        if p.summary(t,s,w)!=r:raise AssertionError((t,s,r))
        yield [t,s,w,r]
class Longest(unittest.TestCase):
    def test_exhaustive(self):
        self.assertEqual(sum(1 for v in checks()),660)
    def test_order(self):
        for t in [[-1],[0],[11],[True],[1.5],[3,2]]:
            with self.assertRaises(ValueError):p.longest(t,10)
    def test_threshold_not_monotone(self):
        # Shorter can fail where a longer window adds a further acknowledgement.
        r=p.summary([1,45],80,[22,23,44,45,46])
        self.assertEqual(r['longest'],45)
        self.assertEqual([x[3]>0 for x in r['rows']],[True,False,False,True,False])
if __name__=='__main__':
    if '--fixtures' in sys.argv:print(json.dumps(list(checks()),separators=(',',':')))
    else:unittest.main()

