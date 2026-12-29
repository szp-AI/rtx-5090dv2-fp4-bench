"""Counter bounds, window arithmetic, and overlap rejection without a GPU."""
from pathlib import Path
from copy import deepcopy
import unittest,sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import duration_profile as t,warp_cycles as w
from stream_protocol import NS,read
class Duration(unittest.TestCase):
    def test_counter_intervals(self):
        samples=[dict(e0_ns=10*j,e1_ns=10*j+3,delta_mJ=15*j) for j in range(9)]
        edges=t.energy_brackets(samples,[3,8,10,11,13,64])
        self.assertEqual(edges,[(0,15),(0,15),(0,15),(0,30),(15,30),(90,105)])
        self.assertEqual(t.difference(edges[0],edges[-1]),[75,105])
        self.assertRaises(ValueError,t.difference,edges[4],edges[0])
        self.assertRaises(ValueError,t.energy_brackets,samples,[2])
        self.assertRaises(ValueError,t.energy_brackets,samples,[81])
        for key,value in [('e0_ns',11),('delta_mJ',100),('e1_ns',99)]:
            bad=deepcopy(samples)
            bad[2][key]=value
            self.assertRaises(ValueError,t.energy_brackets,bad,[15])
    def test_unobserved(self):
        samples=[dict(e0_ns=3*NS*j,e1_ns=3*NS*j+3,delta_mJ=j+1) for j in range(4)]
        self.assertRaises(ValueError,t.energy_brackets,samples,[NS])
    def test_bin(self):
        z=[1950,59000000000,26000000,33000000,50000000,50000000,260,676000,55,123,22000000,22600000]
        r=t.extract(z)
        self.assertEqual(r['sampled_mhz'],2600)
        self.assertGreater(r['event_tops'],r['full_tops'])
        for j,val in enumerate([0,2000,35000000,12,0,-1,0,0,63,261,-1,2000]):
            wrong=z.copy();wrong[j]=val
            self.assertRaises(ValueError,t.extract,wrong)
    @unittest.skipUnless((root/'duration_profile.json').exists(),'no device measurement')
    def test_full(self):
        q=read(root/'duration_profile.json');full=read(root/'gpu_run.json')
        report=t.summary(q,full)
        self.assertEqual(report['achieved'],report['full_deficit_pct']<=0 and full['power']['max_gap_ns']<=NS)
        for k in ['source','last_kernel_ns','fastest_ns','slowest_ns']:
            z=deepcopy(q);z[k]=True
            self.assertRaises(ValueError,t.summary,z,full)
        for j in [0,1,2,3,6,8,10,11]:
            z=deepcopy(q);z['minutes'][3][j]=-1
            self.assertRaises(ValueError,t.summary,z,full)
class Cycles(unittest.TestCase):
    def test_serialization(self):
        intervals=[(5,5,10,110,190),(5,5,20,120,210),(6,6,3,344,575)]
        self.assertEqual(w.longest(intervals),[2,210,575,785])
        self.assertEqual(w.longest(intervals*4),[2,210,575,785])
        for row in [(5,2,10,11,2),(5,5,11,10,2),(5,5,1,3,0),(5,5,1,3,2**63)]:
            self.assertRaises(ValueError,w.longest,[row])
    def test_missing_warps(self):
        sample=[31000000,30500000,5000000000,170,70000000,72000000,12000000000]
        case=dict(control_ns=[30200000]*8,markers=[sample]*8)
        z=w.compute(case,2590)
        self.assertEqual(z['valid'],8)
        self.assertGreater(z['observed_fraction'],.9)
        case['markers'][5]=None
        self.assertEqual(set(w.compute(case,2590)),{'valid','control_tops'})
        case['markers'][2]=sample[:-1]+[123]
        self.assertRaises(ValueError,w.compute,case,2590)
if __name__=='__main__':unittest.main()

