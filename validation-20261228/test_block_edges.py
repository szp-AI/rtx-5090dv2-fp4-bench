"""Integer tick examples with overlapping and touching synthetic intervals."""
from pathlib import Path
import json,sys,random,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import block_edges as b
def examples():
    rng=random.Random(20261229)
    for n in (1,2,4,8,12,24,48):
        for j in range(32):
            t=rng.randrange(2,80)
            if j==0:spans=[(0,t)]*n
            elif j==1:spans=[(0,t//2),(t//2,t)]
            elif j==2:spans=[]
            else:spans=[sorted(rng.sample(range(t+1),2)) for i in range(n)]
            exact=[0]*(n+1)
            for k in range(t):
                exact[sum(lo<=k<hi for lo,hi in spans)]+=1
            if b.bins(spans,n,t)!=exact:raise ValueError('tick integral')
            yield spans,n,t,exact
class Edges(unittest.TestCase):
    def test_intervals(self):
        self.assertEqual(len(list(examples())),224)
        self.assertRaises(ValueError,b.bins,[(0,2),(1,4)],1,4)
        self.assertRaises(ValueError,b.bins,[(1,1)],1,2)
    def test_cta(self):
        v=[(0,0,0,7,20),(0,0,1,9,21),(1,1,0,2,6),(1,1,1,7,16)]
        q=b.schedule(v,2,2,2)
        self.assertEqual(q,dict(counts_ns=[2,9,7],whole_block_sm_ns=7,block_ns=16,
            entry_ns=2,exit_ns=7,max_entry_ns=1,max_exit_ns=5))
        for row in [(0,1,1,9,20),(1,1,1,9,20),(0,0,7,9,8)]:
            self.assertRaises(ValueError,b.schedule,[v[0],row,*v[2:]],2,2,2)
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:print(json.dumps(list(examples())))
    else:unittest.main()
