"""Fabricated durations, no kernel invocation. Both scores and controls tested."""
from pathlib import Path
import sys,unittest,json,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import paired_release as p
def simulated(kind):
    full=kind=='twelve';old=kind=='matrix'
    def batch(j,difference=0):
        v=125000000+(j%7)*1000-difference
        return [v,v-20000]+([v+7100000] if full else [])
    args=(p.t.TAGS,p.t.BASE,p.t.SCREEN,p.t.SALT) if full else p.k.SCREEN if old else p.ko.PARAMS
    test=next(x for x in args[0] if x!=args[1])
    c=dict(screen=[batch(j,1600000*(x['arm']==test)) for j,x in enumerate(p.matched.screen(*args))])
    if full:
        for label,diff in [('placebo',0),('twelve',4000000),('original',0)]:
            c[label]=[batch(i,diff*x['bit']) for i,x in enumerate(p.mirror.plan('q0_repeat'))]
    elif old:
        for label in ('primary','extra'):
            c[label]=[batch(i,40000*x['bit']) for i,x in enumerate(p.k.steps('fold28'))]
    else:
        c['paired']=[batch(i,40000*x['bit']) for i,x in enumerate(p.ko.flat('ii'))]
    d=dict(schema='matched-durations/1',kind=kind,source=p.sources(kind),
        artifacts={s:'f'*64 for s in (p.t.PHASE if full else ['trial'])},
        clocks=c,maximum_gaps_ns=[244001000]*(4 if full else 1),
        compared=44884*p.WORDS if full else (82 if old else 48)*p.k.COUNT,
        device_pass=None,production_th=None)
    d['summary']=p.brief(p.recompute(d,True))
    return d
class Test(unittest.TestCase):
    def test_correct(self):
        for kind in p.TYPES:
            item=simulated(kind)
            x=p.recompute(item)
            self.assertEqual(x['launches'],dict(matrix=1456,order=19584,twelve=44884)[kind])
            self.assertTrue(x['coverage'])
            self.assertIsNone(x['device_pass']);self.assertIsNone(x['production_th'])
            if kind=='order':self.assertTrue(x['repeated'])
            if kind=='twelve':
                self.assertTrue(x['signals']['twelve']['repeatable'])
                self.assertFalse(x['signals']['original']['repeatable'])
    def test_reject(self):
        for kind in p.TYPES:
            x=simulated(kind)
            for k,v in [('compared',1),('artifacts',{}),('source',{}),('production_th',350),
                       ('device_pass',False),('maximum_gaps_ns',[]),('summary',{}),('clocks',{})]:
                self.assertRaises(ValueError,p.recompute,dict(x,**{k:v}))
            t=copy.deepcopy(x);t['clocks']['screen'][0][1]=t['clocks']['screen'][0][0]+10**7
            self.assertRaises(ValueError,p.recompute,t)
            t=copy.deepcopy(x);t['clocks']['screen'].pop()
            self.assertRaises(ValueError,p.recompute,t)
            t=copy.deepcopy(x);t['summary']['first']='not-the-choice'
            self.assertRaises(ValueError,p.recompute,t)
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:
        print(json.dumps([simulated(k) for k in p.TYPES],separators=(',',':'),allow_nan=False))
    else:unittest.main()

