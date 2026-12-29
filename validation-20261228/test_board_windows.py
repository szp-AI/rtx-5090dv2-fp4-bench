"""Clock-sensitive artificial sequences. Never use these as measurements."""
from pathlib import Path
import copy,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import board_windows as b
def synth(watts,tick,pulse=0):
    def row(i):
        t=i*250000000+5000000
        return dict(start_ns=t,e0_ns=t+100000,e1_ns=t+500000,sample_ns=t+1000000,
            delta_mJ=i*tick,W=watts+(pulse if i%4==3 else 0),C=40,limit=400,enforced=400,flags=0)
    return dict(complete=True,samples=[row(i) for i in range(316)])
def stats(v):
    z=dict(format=b.FORMAT,power_cap_W=400,cases={'K780':dict(v,artifact='0'*64)})
    p=b.describe(z)[0]
    return [[p[name][k] for k in ['midpoint_5pct','all_choices_5pct','over','below']] for name in ['full','settled']]
def examples():
    for args in [(400,100000),(400,101000),(370,100000),(390,97499,110),(390.,100000,13)]:
        d=synth(*args);v=b.get(d);yield d,v,stats(v)
class Meter(unittest.TestCase):
    def test_traces(self):
        q=list(examples())
        self.assertEqual(q[0][1]['above_400_lower'],0)
        self.assertEqual(q[0][1]['above_400_upper'],q[0][1]['complete_60s'])
        self.assertTrue(q[1][2][1][2])
        self.assertEqual(q[1][1]['above_400_lower'],q[1][1]['complete_60s'])
        self.assertFalse(q[2][2][1][0])
        self.assertEqual(q[3][2][1][:2],[True,False])
        self.assertTrue(q[4][2][1][1])
    def test_invalid(self):
        d=synth(400,100000)
        for change in [dict(C=63),dict(limit=420),dict(enforced=350),dict(delta_mJ=1),
                       dict(flags=128),dict(e1_ns=0)]:
            v=copy.deepcopy(d);v['samples'][27].update(change)
            self.assertRaises(ValueError,b.get,v)
        d['complete']=False
        self.assertRaises(ValueError,b.get,d)
    def test_gap(self):
        d=synth(400,100000)
        del d['samples'][49:60]
        self.assertRaises(ValueError,b.get,d)
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:print(json.dumps(list(examples())))
    else:unittest.main()
