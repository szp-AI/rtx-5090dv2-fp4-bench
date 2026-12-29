"""Fixed and extended FP4 summary replay. In-memory synthetic tests only."""
from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import patch
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import fp4_trial as f
from test_trials import simulate


def build():
    raw={'legacy.json':dict(pick='c8x64')}
    original={}
    for phase in f.STAGES:
        pick=None if phase=='screen' else ('c8x64' if phase=='r61' else original['screen']['picks'][phase])
        doc=simulate(phase,pick)
        raw[phase+'.json.gz']=doc
        original[phase]=f.result(doc,phase,pick)
    original['duration_choice']=f.nominate(original)
    extended=deepcopy(original)
    for phase in f.STAGES:
        sample=raw[phase+'.json.gz']['samples']
        rows=[x for x in raw[phase+'.json.gz']['rows'] if x['phase'] in ('screen','paired')]
        lo=max(i for i,x in enumerate(sample) if x['sample_ns']<=rows[0]['include_start'])
        hi=min(i for i,x in enumerate(sample) if x['start_ns']>=rows[-1]['checked_ns'])
        def gap(k,v):
            return max(sample[i+1][v]-sample[i][k] for i in range(lo,hi))
        info=extended[phase]['telemetry']
        info.update(entry_gap_ns=gap('start_ns','start_ns'),
                    energy_gap_bound_ns=gap('e0_ns','e1_ns'),
                    power_gap_bound_ns=gap('e1_ns','sample_ns'),
                    sample_gap_bound_ns=gap('start_ns','sample_ns'))
        info['max_gap_ns']=info['sample_gap_bound_ns']
    return raw,original,extended


class Variants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data,cls.basic,cls.bound=build()

    def replay(self,saved):
        raw={**self.data,'result.json':saved}
        reader=f.read
        def load(path):
            return raw[path.name] if path.name in raw else reader(path)
        with patch.object(f,'read',load):
            return f.audit(Path('unused'))

    def test_whole(self):
        for v in (self.basic,self.bound):
            self.assertEqual(v,self.replay(v))

    def test_mixed(self):
        for phase in f.STAGES:
            v=deepcopy(self.bound)
            v[phase]=self.basic[phase]
            with self.assertRaises(ValueError):
                self.replay(v)

    def test_one_tick(self):
        for phase in f.STAGES:
            for k in ('entry_gap_ns','energy_gap_bound_ns','power_gap_bound_ns',
                      'sample_gap_bound_ns','max_gap_ns'):
                v=deepcopy(self.bound)
                v[phase]['telemetry'][k]+=1
                with self.assertRaises(ValueError):
                    self.replay(v)

    def test_scores_and_rows(self):
        for saved in (self.basic,self.bound):
            v=deepcopy(saved)
            v['duration_choice']='invalid'
            with self.assertRaises(ValueError):
                self.replay(v)
            with patch.dict(self.data['scale.json.gz']['rows'][-1],errors=1):
                with self.assertRaises(ValueError):
                    self.replay(saved)


if __name__=='__main__':
    unittest.main()
