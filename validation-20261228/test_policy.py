"""Test the counter reader and status logic without NVML or a workload."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from policy_probe import Field,unpack,compare
class PolicyTest(unittest.TestCase):
    def sample(self,kind=3,rc=0):
        f=Field();f.fieldId=74;f.valueType=kind;f.nvmlReturn=rc
        f.value.ull=41722557819;f.timestamp=3_000_000
        return f
    def pair(self,us=1_000_000,d=0,kind=3,rc=0):
        x=self.sample();y=self.sample(kind,rc)
        y.value.ull+=d;y.timestamp+=us
        a=100_000_000
        return compare((a,a+1000,{'x':unpack(x,74)}),
            (a+10**9,a+10**9+10_000,{'x':unpack(y,74)}))['results']['x']
    def test_fields(self):
        for k in (3,4):
            self.assertEqual(unpack(self.sample(k),74)['ns'],41722557819)
            self.assertEqual(self.pair(d=456555000,kind=k)['counter_ns'],456555000)
        for k in (0,1,2,5,6):
            self.assertEqual(self.pair(kind=k)['state'],'unavailable')
        self.assertEqual(self.pair(rc=3),dict(state='unavailable',types=[3,None],status=[0,3]))
        self.assertEqual(self.pair()['counter_ns'],0)
        self.assertEqual(self.pair(us=0)['state'],'inconsistent')
        self.assertEqual(self.pair(us=1300000)['state'],'out-of-bracket')
        self.assertEqual(self.pair(us=900000)['state'],'out-of-bracket')
        for v in (-5,1_000_010_000):self.assertEqual(self.pair(d=v)['state'],'inconsistent')
    def test_wrong_engine(self):
        with self.assertRaises(ValueError):unpack(self.sample(),75)
        x=self.sample();x.scopeId=1
        with self.assertRaises(ValueError):unpack(x,74)
    def test_separation(self):
        with self.assertRaises(ValueError):compare((1,5,{}),(5,12,{}))
        with self.assertRaises(ValueError):compare((1,5,{}),(6,12,{'x':{}}))
if __name__=='__main__':unittest.main()

