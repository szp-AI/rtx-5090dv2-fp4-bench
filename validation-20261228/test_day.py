"""Regression on artificial fixed days, edge counts and model-only planning."""
from pathlib import Path
import sys,copy,unittest,math,bisect
sys.path.insert(0,str(Path(__file__).resolve().parent))
import prl_day as p
from prl_review import DAY,WORK,Log,TARGET
def fixture():
    n=p.fixed.ADDITIONAL+DAY
    events=[[j,'ok',450,100] for j in range(30,n,30)]
    ack=[r[0] for r in events]
    events+= [[j,'stale',841,101] for j in range(1444,n,14440)]
    events.sort()
    rows=[[t,2834,bisect.bisect_right(ack,t),0,55,45,400,14001,2775,1040] for t in range(60,n+1,60)]
    group=dict(first=0,last=n,version='2.23.0',jobs=list(range(1,n,10)),reports=rows,outcomes=events)
    src=dict(schema='peakminer-numeric-1',unit=WORK,parts=[group])
    src['binding']=p.fixed.bind(src,1750000000,'55'*32)
    return Log(src)
class TestDays(unittest.TestCase):
    def test_valid(self):
        data=fixture();plan=data.binding['plan'];a,b=p.fixed.OFFSETS
        self.assertRaises(ValueError,p.build,data,a,b)
        for n,m in ((a,a+2340),(a-1,b-1),(a,b+1),(a+1,b),(0,2355)):
            self.assertRaises(ValueError,p.build,data,n,m,True)
        r=p.build(data,a,b,True)
        self.assertRaises(ValueError,p.verify,r)
        x=p.verify(r,plan)
        self.assertEqual(x['disjoint']['n'],7)
        for shift in [0,2340,2354,2356,86400]:
            self.assertRaises(ValueError,p.verify,dict(r,difference_s=shift),plan)
        self.assertEqual(x['fixed']['additional_needed'],TARGET-2880)
        self.assertEqual(x['fixed']['hour_counts']['lo'],120)
        for role in ('fixed','overlap','disjoint'):
            self.assertLess(abs(sum(x[role]['components'].values())+x[role]['accepted_th']-400),1e-12)
        for name in ('leaving','entering'):
            q=copy.deepcopy(r);q[name][1]+=1
            self.assertRaises(ValueError,p.verify,q,plan)
        q=copy.deepcopy(r);q['fixed']['hours_unordered'][0][1]+=1
        self.assertRaises(ValueError,p.verify,q,plan)
        self.assertRaises(ValueError,p.exposure,data,b+1)
    def test_threshold(self):
        for n in (0,1100,3836,3837,3900):
            f=p.decompose([86400,n,3,2,3,3,0,0,86400,3000*86400,0])
            self.assertEqual(f['passed_day'],n>=3837)
        self.assertFalse(p.decompose([86399,3837,0,0,0,0,0,0,86399,3000*86399,0])['passed_day'])
    def test_model(self):
        # Independent sum of the upper tail at the plan point.
        x=p.sufficient(.95)*DAY*1e12/WORK
        terms=[math.exp(j*math.log(x)-x-math.lgamma(j+1)) for j in range(TARGET,6000)]
        self.assertAlmostEqual(sum(terms),.95,9)
        self.assertLess(p.sufficient(.5),p.sufficient(.9))
        self.assertLess(p.sufficient(.9),p.sufficient(.95))
        self.assertEqual(p.equal_amount(0,1),400.)
if __name__=='__main__':unittest.main()
