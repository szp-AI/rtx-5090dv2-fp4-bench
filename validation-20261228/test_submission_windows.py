"""Small independent discrete checks of generously credited no-submission times."""
import sys,json,random,itertools,unittest
from types import SimpleNamespace
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from submission_windows import cap,paired,HORIZON,TESTS

def reference(jobs,receipts,T,e):
    # Count the integer cells one at a time. Last admissible cell index is
    # obtained using the *unrounded* upper endpoint of a submission.
    boundaries=set(jobs);beg=0;touched=set()
    unused=0;line=[0]*HORIZON
    for s in range(T):
        if s in boundaries:beg=s
        right=min([t for t in boundaries if t>beg]+[T])
        def prior(a,m):
            left=(a-e)*1000-m
            limit=(a+1+e)*1000-m
            return beg<a<=right and left>=(beg+1)*1000 and limit<=1000*s
        if any(prior(*item) for item in receipts):
            touched.add(beg);continue
        unused+=1
        if s-beg<HORIZON:line[s-beg]+=1
    return dict(reduced=len(touched),remaining_s=unused,curve=line)

def cases():
    rng=random.Random(36268)
    for i in range(128):
        n=rng.randint(1,130);jobs=sorted(rng.randint(1,n) for _ in range(i%19))
        pay=sorted((rng.randint(1,n),rng.choice([0,1,999,1000,1001,2250,rng.randint(2,5000)])) for _ in range(i%22))
        for e in TESTS:yield [jobs,pay,n,e,reference(jobs,pay,n,e)]
def groups():
    for left,right,day,k in itertools.product((0,1),(99,100),(10,20,21,50),(0,1,2,3,4,5)):
        jobs=[20,20+day];values=[25,25,27,41,44,45,46,52,61]
        q=dict(first=0,last=100,jobs=jobs,reports=[[85,1,k]],outcomes=[[z,'ok',600,None] for z in values])
        view=dict(q,outcomes=q['outcomes'][:k])
        b=paired(SimpleNamespace(supported=[view]),left,right)
        yield [[q],left,right,b]
class Windows(unittest.TestCase):
    def test_segments(self):
        for a,b,n,e,ref in cases():self.assertEqual(ref,cap(a,b,n,e))
    def test_isolation(self):
        # Just separated, both windows are retained. The receipt at 40 is
        # outside both measured bands. Equal seconds count independently.
        row=dict(first=0,last=65,jobs=[21,42],outcomes=[[t,'ok',250,None] for t in [11,25,25,40,47]])
        log=SimpleNamespace(supported=[row])
        q=paired(log,0,65)
        self.assertEqual(q,dict(jobs=2,seconds=12,before=1,after=3,after_in_12s=3,jobs_with_submit=2,
           both=1,neither=0,less=0,more=2))
        row['jobs'][1]=41
        self.assertEqual(paired(log,0,65)['jobs'],0)
    def test_rejection(self):
        for jobs,pay in [([2,1],[]),([0],[]),([],[(2,-5)]),([],[(2,1),(1,1)]),([],[(-1,5)]),([False],[])]:
            self.assertRaises(ValueError,cap,jobs,pay,3,1)
    def test_ambiguity(self):
        # Reporting latency shifted by one millisecond at the boundary;
        # a potentially earlier submission cannot shorten the interval.
        a=cap([5],[(9,2000)],18,1)
        self.assertEqual(a['remaining_s'],9)
        b=cap([5],[(9,2001)],18,1)
        self.assertEqual(b['remaining_s'],18)
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:print(json.dumps(dict(cases=list(cases()),groups=list(groups())),separators=(',',':')))
    else:unittest.main()
