"""Pure-CPU regression examples for the order experiment, never device evidence."""
from pathlib import Path
import sys,copy,unittest,random
sys.path.insert(0,str(Path(__file__).resolve().parent))
import korder_trial as t
from test_trials import Simulation
def fake(gain=0):
    s=Simulation()
    mark=s.checkpoints[12][0]-500
    d=dict(contract=t.sealed(),capacity={p+q:1 for p in t.TAGS for q in ('','_check')},
           bench_start_ns=mark,checks=[],screen=[],paired=[])
    for phase in ('screen','paired'):
        if phase=='paired':d['pick']=t.matched.rank(d['screen'],*t.PARAMS,t.k.MAC)[0][0]
        p=d.get('pick')
        for group in t.groups(p):
            s.cp()
            r=t.RECORDS[group[0]['index']]
            for arm in ([t.BASE,p] if p else t.TAGS):
                s.cp();s.t+=31_000_000;s.cp();s.t+=5_000_000;s.cp();s.t+=28_000_000
                d['checks'].append(dict(tag=arm,seed=r['seed'],digest=r['digests'],physical=r['digests'],
                    lanes=t.k.COUNT,guards=True,stopped=True,selected=r['selected'],count=r['selections']))
            for x in group:
                s.cp();s.t+=1_000_000
                a=s.t-mark;ns=103_000_000
                if phase=='screen':ns-=1_000_000*(x['arm']=='pp')
                else:
                    q=x['side']+x['index']+x['position']
                    ns+=int(q%2==0)*1_000_000
                    ns+=x['ordinal']*(q+2)*58
                    ns-=gain*x['bit']
                d[phase].append(dict(**x,count=4,begin=a,end=a+ns,event_ns=ns-10000,wall_ns=ns,
                        selected=4*r['selections'],pre=[399.,50,2820,99,4,400.]))
                s.t+=ns
    s.finish(d)
    return d

class Ordering(unittest.TestCase):
    def test_cross(self):
        self.assertEqual(len(t.flat(None)),80)
        for tag in t.TAGS:
            if tag=='cc':continue
            entries=t.flat(tag)
            self.assertEqual(len(entries),4816)
            self.assertEqual(len(t.cells(entries)),384)
            self.assertEqual(len({(x['history'],x['position'],x['index'],x['side'],x['half'],x['arm']) for x in entries if x['position']>=0}),1536)
    def test_sequences(self):
        b=t.build
        self.assertEqual(len({b.checked(b.order(k))['order'] for k in b.CASES}),16)
        for name in b.CASES:
            seq=b.order(name)
            self.assertEqual(b.order(name,True),b.order('cc'))
            seq[0],seq[-1]=seq[-1],seq[0]
            self.assertRaises(ValueError,b.checked,seq)
    def test_replay(self):
        a=t.replay(fake())
        self.assertFalse(a['direction_repeated'])
        self.assertEqual((a['checked_lanes'],a['distinct_cpu_lanes'],a['timed_launches']),(33423360,2785280,19584))
        self.assertIsNone(a['sustained_mining'])
        self.assertEqual(a['order'][0],'pp')
        for x in a['trial']['clocks'].values():
            self.assertEqual(x['all']['change_pct'],0)
            self.assertEqual(x['wins'],0)
        self.assertTrue(t.replay(fake(5_000_000))['direction_repeated'])
        self.assertFalse(t.replay(fake(-5_000_000))['direction_repeated'])
    def test_changes(self):
        d=fake();self.assertEqual(len(d['checkpoints']),5065)
        for key,v in [('contract','mismatch'),('complete',1),('pick','ii'),('seen',False),
                      ('bench_start_ns',0),('capacity',{}),('rechecks',[[1]])]:
            self.assertRaises(ValueError,t.replay,dict(d,**{key:v}))
        for group,pairs in [('checks',[('tag','cc'),('physical','x'),('count',False),('stopped',False),('lanes',1)]),
                 ('paired',[('event_ns',140_000_000),('wall_ns',0),('selected',-1),('index',0),
                            ('position',100),('arm','xyz'),('begin',False),('count',3),('half',False)]),
                 ('screen',[('pre',[400.,55,2750,100,4,401]),('event_ns',300_000_000),('side',9)]),
                 ('samples',[('limit',399),('C',64)])]:
            for key,v in pairs:
                x=copy.deepcopy(d);x[group][7][key]=v
                self.assertRaises(ValueError,t.replay,x)
        for key in ('paired','checks','checkpoints','screen'):
            self.assertRaises(ValueError,t.replay,dict(d,**{key:d[key][:-1]}))
if __name__=='__main__':unittest.main()
