"""No device, network or real log. Include jump adversaries and endpoint ties."""
from pathlib import Path
from copy import deepcopy
import sys,unittest,random
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_power_window as test,power_window as p,coincident_day as c
B=p.B
class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q=test.example(8)
        cls.doc=p.calculate(*cls.q,start=test.W+1_300_000_000)
        cls.band=c.bracket(*cls.q,cls.doc)
    def test_endpoints(self):
        left,right=self.band
        self.assertTrue(left[0]<test.W+2*B+200000<left[1])
        self.assertTrue(right[0]<test.W+(2+86400)*B+200000<right[1])
        x,y,a,b=self.q;cut=self.doc['elapsed_day']['right'][0]
        altered=b[:];altered[cut]-=500_000_000
        self.assertRaises(ValueError,c.bracket,x,y,a,altered,self.doc)
        mid=a[:];mid[-100]=a[1]
        self.assertRaises(ValueError,c.bracket,x,y,mid,b,self.doc)
    def test_hits(self):
        h=[0,1,2,3,3,4,5,6,7,8,9]
        self.assertEqual(c.count_at(h,[2*B,2*B],[6*B,6*B],0),[4,6])
        self.assertEqual(c.count_at(h,[2*B,2*B],[6*B,6*B],1),[1,8])
        rand=random.Random(455)
        for k in range(500):
            left=sorted(rand.randrange(10*B,13*B) for j in range(2))
            right=sorted(rand.randrange(30*B,36*B) for j in range(2))
            sec=sorted(rand.randrange(50) for i in range(130))
            for e in c.UNCERTAIN:
                n,m=c.count_at(sec,left,right,e)
                self.assertTrue(0<n<=m<=130)
                for l,r in zip(left,right):
                    count=sum(l<t*B+rand.randrange(-e*B,(e+1)*B)<=r for t in sec)
                    self.assertTrue(n<=count<=m)
    def test_errors(self):
        for a,b,good,maybe in [(3836,3836,False,False),(3836,3837,False,True),(3837,3840,True,True)]:
            mock=[[a-i,b+i] for i in range(3)]
            v=c.public_result(self.doc,self.band,mock,a,'test',mock,a)
            self.assertRaises(ValueError,c.verify,v)
            d=c.verify(v,'test');j=d['elapsed_day'][0]
            self.assertEqual((j['certain_at_goal'],j['possible_at_goal']),(good,maybe))
            self.assertLess(j['board_joule_per_accepted_TH'][0],1.001)
            self.assertLessEqual(j['board_joule_per_accepted_TH'][0],j['board_joule_per_accepted_TH'][1])
            for key,val in [('matched_limit_coverage',False),('deviations',[1,0]),('missing',[0,2]),
                ('seconds',86399),('work',2**54),('goal',399),('utc_duration_ns',[0,1]),
                ('energy_mJ',[10,9]),('elapsed_accepted',[[3837,3838],[3838,3838],[3836,3840]])]:
                self.assertRaises(ValueError,c.verify,dict(v,**{key:val}),'test')
if __name__=='__main__':unittest.main()

