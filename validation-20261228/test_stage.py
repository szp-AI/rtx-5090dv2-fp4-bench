"""All clocks here are artificial. No device access."""
from pathlib import Path
import unittest,copy,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage_balance as b,test_trials as short,test_twelve as more
def fixture():
    d=short.simulate('r61','c8x64')
    seq=list(short.matched.schedule('q0','c8x64',list(range(1,9))))
    return d,seq
class Check(unittest.TestCase):
    def test_short(self):
        r=b.collect(*fixture())
        self.assertEqual(r['unscored'],32)
        m=b.result(r,'short')
        self.assertEqual([m['all'][key]['batches'] for key in ('base','candidate')],[64,64])
        self.assertEqual(m['all']['matched_batches_per_arm'],32)
        for v in m.values():
            self.assertEqual(v['joint_gain_pct'][:2],[0,0])
            self.assertEqual(v['base']['last_observation_limit_pct'],100.)
        self.assertRaises(ValueError,b.result,r,'mirrored')
    def test_mirrored(self):
        d=more.mock('placebo',more.t.AUX)
        z=b.collect(d,more.mirror.plan(more.t.AUX))
        self.assertEqual(z['unscored'],1640)
        r=b.result(z,'mirrored')
        self.assertEqual(r['all']['matched_batches_per_arm'],960)
        for key in ('prior_sample','prior_unread'):
            self.assertEqual(r[key]['matched_batches_per_arm'],480)
            for arm in ('base','candidate'):self.assertEqual(r[key][arm]['batches'],512)
        self.assertEqual(r['all']['joint_gain_pct'][:2],[0,0])
    def test_timing(self):
        for idx in (0,1,3,4,5,6,99,-1):
            d,q=fixture();v=d['rows'][idx];v['event_ns']=v['wall_ns']+5000000
            self.assertRaises(ValueError,b.collect,d,q)
        d,q=fixture()
        d['samples'][1]['sample_ns']=d['samples'][0]['sample_ns']
        self.assertRaises(ValueError,b.collect,d,q)
    def test_summary(self):
        d=b.collect(*fixture())
        for j in range(15):
            v=copy.deepcopy(d);v['cells'][2][j]=-1
            self.assertRaises(ValueError,b.result,v,'short')
        for op in ('remove','repeat','change','unordered'):
            v=copy.deepcopy(d);r=v['cells']
            if op=='remove':r.pop()
            elif op=='repeat':r.append(r[-1])
            elif op=='change':r[-1][6]+=1
            else:r.reverse()
            self.assertRaises(ValueError,b.result,v,'short')
if __name__=='__main__':unittest.main()

