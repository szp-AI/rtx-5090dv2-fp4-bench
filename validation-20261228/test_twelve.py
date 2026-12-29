"""Host-only checks. All timing examples here are fabricated."""
from pathlib import Path
import unittest,random,copy,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from stream_protocol import OPS,WORDS
from test_trials import Simulation
import twelve_trial as t,mirror,twelve_build as b
PARENT='d'*64

def mock(phase,pick,parent=PARENT):
    s=Simulation()
    doc=dict(**t.identity(phase,pick,parent),rows=[])
    doc['device_capacity']={key:1 for key in doc['arms']}
    for mode,i,side,arm,n in t.records(pick):
        x=s.t+10;s.cp();a=s.t+500;s.t=a+n*31_000_000
        z=s.t;s.cp();s.t+=n*2_000_000
        doc['rows'].append(dict(phase=mode,index=i,side=side,tag=arm,count=n,words=WORDS*n,
            errors=0,boundaries=True,include_start=x,begin_ns=a,end_ns=z,checked_ns=s.t,event_ns=z-a-11000,wall_ns=z-a))
    s.finish(doc)
    return doc
class Check(unittest.TestCase):
    def test_arms(self):
        self.assertEqual(t.read(t.root/'twelve_plan.json'),t.plan())
        self.assertEqual(len(t.SPEC['cases']),81)
        self.assertEqual(len(t.SPEC['selected']),27)
        self.assertEqual(set(b.coverage(x) for x in b.LAYOUT),set(t.SPEC['layouts'].values()))
        self.assertEqual(len(set(a['text'] for a in t.SPEC['cases'].values())),81)
        for name,x in t.SPEC['cases'].items():
            self.assertEqual(x['plan'],b.cases()[name])
            self.assertEqual(x['loop']['mma']*(65536//x['plan']['u'])*x['grid']*(x['nt']//32)*16*8*128*2,OPS)
            self.assertEqual(len(x['loop']['destinations']),12)
            self.assertEqual(x['loads']+x['stores']+x['stack'],0)
    def test_simulation(self):
        a=mirror.demo()
        self.assertAlmostEqual(a['old_gain'],2.390438247)
        self.assertTrue(a['old_nomination'])
        self.assertEqual((a['matched_gain'],a['matched_gain_with_drift']),(0,0))
        def pair(key,gain):return mirror.verify(key,list(mirror.simulated(mirror.plan(key),gain)))
        base=pair(t.AUX,0)
        self.assertFalse(mirror.screen_signal(pair('probe',0),base)['repeatable'])
        self.assertTrue(mirror.screen_signal(pair('probe',5_000_000),base)['repeatable'])
        self.assertFalse(mirror.screen_signal(pair('probe',5_000_000),pair(t.AUX,7_000_000))['repeatable'])
    def test_change_order(self):
        x=list(mirror.simulated(mirror.plan('x')))
        for j in sorted(set([0,len(x)-1,*range(0,len(x),107)])):
            r=x[j]
            orig=r['index'];r['index']=1+orig%8
            self.assertRaises(ValueError,mirror.verify,'x',x)
            r['index']=orig
        self.assertRaises(ValueError,mirror.verify,'x',x[::-1])
    def test_independent_cell_drift(self):
        # Alternate costs AND slopes within each position/lag pair.
        rng=random.Random(92654)
        for _ in range(32):
            r=mirror.plan('x')
            for a,b in mirror.cells(r).values():
                cost=rng.randint(90_000_000,200_000_000)
                slope=rng.randint(-9_000,9_000)
                for x in a+b:
                    v=cost+slope*x['ordinal']
                    x.update(wall_ns=v,event_ns=v-17_000,checked_span_ns=v+4_000_000,count=4)
            for x in r:
                if x['position']<0:x.update(count=4,wall_ns=120000000,event_ns=119000000,checked_span_ns=122000000)
            for m in mirror.verify('x',r)['clocks'].values():
                self.assertEqual(m['joint']['gain_pct'],0)
                self.assertEqual(m['faster_cells'],0)
    def test_chain(self):
        prior=dict(duration_choice='c8x64')
        out=t.run_all(prior,lambda p,k,r:t.validate(mock(p,k,r),p,k,r))
        self.assertIsNone(out['qualified'])
        self.assertTrue(out['coverage'])
        self.assertEqual([x['launches'] for x in out['phases'].values()],[616,14756,14756,14756])
        self.assertEqual(sum(x['words'] for x in out['phases'].values()),44884*WORDS)
        self.assertFalse(any(x['repeatable'] for x in out['signals'].values()))
    def test_corruption(self):
        pick=t.SPEC['selected'][0]
        a=mock('twelve',pick);score=t.validate(a,'twelve',pick,PARENT)
        self.assertIsNone(score['device_pass'])
        def fail(x):self.assertRaises(ValueError,t.validate,x,'twelve',pick,PARENT)
        for k,v in [('parent','x'),('plan','x'),('phase','screen'),('complete',False),
                    ('device_capacity',{pick:20}),('seen',False),('inputs','x')]:
            fail(dict(a,**{k:v}))
        for k,v in [('errors',1),('words',0),('event_ns',140_000_000),('boundaries',False),('include_start',0),
                    ('count',4.0),('checked_ns',a['end_ns']),('tag','unknown'),('index',0),('side',5)]:
            d=copy.deepcopy(a);d['rows'][50][k]=v;fail(d)
        d=copy.deepcopy(a);d['samples'][14]['enforced']=410;fail(d)
        d=copy.deepcopy(a);d['checkpoints'].pop(-3);fail(d)
if __name__=='__main__':unittest.main()
