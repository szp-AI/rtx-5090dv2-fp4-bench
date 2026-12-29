"""Count all feasible placements on small grids and confirm the exact minimum."""
from pathlib import Path
from itertools import product
import sys,unittest,json,random
sys.path.insert(0,str(Path(__file__).resolve().parent))
import clock_consistency as c
def fixture():
    raw=random.Random(170)
    for _ in range(650):
        times=[];u=[0];n=[0];last=0
        for i in range(4):
            a=last+raw.randint(1,5);last=a+raw.randrange(4)
            times.append([a*1000,last*1000])
            if i:
                u.append(u[-1]+raw.randrange(8))
                n.append(n[-1]+1000*raw.randrange(7))
        yield times,u,n,c.fit(times,u,n)
    for increments in product((0,1,500000,999999,1000000,1000001,1500000,2000000),repeat=3):
        ticks=[[j*1000000,j*1000000] for j in range(4)]
        u=[1000*j for j in range(4)]
        n=[0]
        for v in increments:n.append(n[-1]+v)
        yield ticks,u,n,c.fit(ticks,u,n)
class Test(unittest.TestCase):
    def test_exact(self):
        for t,u,n,r in fixture():
            legal=[]
            for placement in product(*(range(a,b+1,1000) for a,b in t)):
                if any(placement[j+1]-placement[j]<n[j+1]-n[j] for j in range(3)):continue
                z=[v-1000*q for v,q in zip(placement,u)]
                legal.append(max(z)-min(z))
            self.assertEqual(r['least_slack_ns'],min(legal,default=None))
            self.assertEqual(r['compatible'],bool(legal) and min(legal)<=c.LIMIT)
    def test_missed_pairs(self):
        report=c.fit([[i*10**6,i*10**6+500000] for i in range(4)],
            [0,1000,2000,3000],[0,1000001,3000001,3000001])
        self.assertEqual(report['reference_excess_ns'],1000001)
        self.assertFalse(report['compatible'])
    def test_valid_record(self):
        a=[[i*1000,i*1000+50] for i in range(4)]
        invalid=c.fit(a,[0,1,2,3],[0,1,1999,2000])
        self.assertFalse(invalid['compatible'])
        self.assertEqual(invalid['host_excess_ns'],948)
        x=c.fit(a,[0,1,2,3],[0,999,1999,2000])
        self.assertTrue(x['compatible'])
        r={'fields':{'p':{'state':'reported'}},'alignment':{'p':x}}
        self.assertTrue(c.check(r))
        x['compatible']=False
        self.assertRaises(ValueError,c.check,r)
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:print(json.dumps(list(fixture()),separators=(',',':')))
    else:unittest.main()

