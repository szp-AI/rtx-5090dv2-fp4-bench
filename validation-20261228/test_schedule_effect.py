"""Small fixed tests for same-input replacements and most optimistic envelopes."""
from pathlib import Path
from itertools import product
from copy import deepcopy
import json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import schedule_effect as se
class Costs(unittest.TestCase):
    def test_extremes(self):
        for small,edge,big in product((1,10000000),(se.SLOW,),(se.SLOW+1,se.SLOW*2)):
            for counts in product(range(9),repeat=2):
                m,n=counts
                if m+n>8:continue
                t=[small]*m+[edge]*n+[big]*(8-m-n)
                row=se.one([dict(wall_ns=v,event_ns=max(1,v-1)) for v in t])
                se.validate(row)
                self.assertEqual(row[2],8-m-n)
                observed=sum(v if v<=se.SLOW else min(t) for v in t)
                self.assertEqual(observed,row[0]-row[3]+row[2]*row[4])
    def test_record(self):
        p=se.ROOT/'schedule_effect.json'
        data=json.loads(p.read_bytes())
        y=se.verify(data)
        self.assertEqual(y['tagged'],38);self.assertEqual(y['other'],50)
        self.assertTrue(all(not q['fallbacks'] for q in y['results'].values()))
        self.assertAlmostEqual(y['reference'],2294.26934116)
        self.assertLess(max(q['trimmed'] for q in y['results'].values()),2298.)
        self.assertGreater(y['bundles']['all']['best_input'],2304.)
        for k,v in [('fixed_duration',1800),('threshold_ns',se.SLOW+1),('source',se.REPORT),('logical',1)]:
            self.assertRaises(ValueError,se.verify,{**data,k:v})
        for j,v in enumerate([0,0,9,10000,1,-1]):
            altered=deepcopy(data);altered['groups']['aa'][2][j]=v
            self.assertRaises(ValueError,se.verify,altered)
if __name__=='__main__':unittest.main()

