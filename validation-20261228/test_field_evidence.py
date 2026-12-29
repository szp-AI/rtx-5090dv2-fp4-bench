"""Mutation tests of the numeric publication, independent of device availability."""
import sys,copy,unittest
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import field_evidence as v
class Summary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q=v.read(root/'field_summary.json')
    def test_outcome(self):
        z=v.validate(self.q)
        self.assertEqual((z['confirmed_th'],z['shortfall'],z['passed_local']),(v.prl.rate(2633),1204,False))
        self.assertIsNone(z['energy']['day_kWh'])
        self.assertEqual(z['short_trials']['tag'],'q0')
        self.assertEqual(z['short_trials']['checked_words'],2900*v.WORDS)
    def test_damage(self):
        for path,bad in [('nominated','c8x64'),('pool_settlement',True),('meter.confirmed',2240),
                         ('meter.times_s',[2355,10844,73200]),('meter.duration_ns',[90000000,100]),
                         ('fp4.r61.capacity.q0',4),('fp4.eight.launches',1),('fp4.scale.label','q0')]:
            doc=copy.deepcopy(self.q);d=doc;components=path.split('.')
            for k in components[:-1]:d=d[k]
            d[components[-1]]=bad
            self.assertRaises(ValueError,v.validate,doc)
        for phase in v.trial.STAGES:
            for field in ('wall','event','removed'):
                d=copy.deepcopy(self.q)
                batch=d['fp4'][phase]['timed_batches']
                if field=='removed':batch.pop()
                else:batch[3][field=='event']=0
                self.assertRaises(ValueError,v.validate,d)
if __name__=='__main__':unittest.main()
