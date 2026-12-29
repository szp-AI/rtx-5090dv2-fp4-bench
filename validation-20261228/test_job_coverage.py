"""Compare the exposure histogram against a literal finite timeline."""
import sys,json,unittest,itertools,random
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import job_coverage as j
def cases():
    rng=random.Random(235473)
    def enumerate_jobs():
        for n in range(4):yield from itertools.combinations_with_replacement(range(1,6),n)
        for _ in range(64):
            yield sorted(rng.choices(range(1,85),k=rng.randrange(0,45)))
    for i,events in enumerate(enumerate_jobs()):
        width=5 if i<56 else 84
        gaps=j.gap_counts(list(events),width)
        tests=[]
        for ms in [0,1,999,1000,1001,12240,15827,15828,31999,32000]:
            used=bytearray(width*1000)
            for start in (0,*events):
                a=start*1000;b=min(a+ms,len(used))
                used[a:b]=b'\x01'*(b-a)
            v=used.count(1)
            if v!=j.union_ms(gaps,ms):raise ValueError('different union')
            tests.append([ms,v])
        yield events,width,tests
class Union(unittest.TestCase):
    def test_brute(self):
        self.assertEqual(sum(1 for v in cases()),120)
    def test_bad(self):
        for data in [[0],[3,2],[True],[12]]:
            self.assertRaises(ValueError,j.gap_counts,data,10)
        self.assertRaises(ValueError,j.union_ms,[1],1001)
        for v in [-1,True,.2]:
            self.assertRaises(ValueError,j.union_ms,[1],v)
    def test_bound(self):
        # Clock error +/- 1 second. Include carry-in and two updates.
        # The same padded duration starting at each logged time bounds the
        # joint union, including windows extending over either boundary.
        for u,v in itertools.combinations_with_replacement(range(1,7),2):
            g=j.gap_counts([u,v],6)
            for job_len in [0,1,2,3]:
                worst=j.union_ms(g,1000*(job_len+2))
                for a,b,c in itertools.product([-1,0,1],repeat=3):
                    slots=set()
                    for start in [a,u+b,v+c]:
                        slots.update(q for q in range(start,start+job_len) if 0<=q<6)
                    self.assertLessEqual(len(slots)*1000,worst)
    def test_meter(self):
        d=dict(jobs=4,readings=24,total_pct=2300,high=22,any_high=4,all_high=3,zero=0)
        j.checkmeter(dict(announcements=30,isolated=8,before=d,after=d))
        for q in [dict(total_pct=2401),dict(any_high=2),dict(zero=3),dict(readings=20)]:
            self.assertRaises(ValueError,j.checkmeter,dict(announcements=30,isolated=8,before=d,after=dict(d,**q)))
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:print(json.dumps(list(cases())))
    else:unittest.main()
