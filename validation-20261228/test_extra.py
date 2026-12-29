"""Pure schedule, assignment and counterexamples. No measurements."""
from pathlib import Path
import sys,unittest,copy
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import extra_layout as b,extra_plan as p,extra_trial as a,section_limits as limits
from test_trials import Simulation
from stream_protocol import NS,read
def sample(eligible,gains=None):
    result=[];gains=gains or {}
    for group in p.sections(eligible):
        q=[]
        for x in group:
            tag=x['tag']
            t=104000000+31*x['position']-gains.get(tag,0)
            q.append([t,t-16000])
        result.append(q)
    return result
def fabricated():
    rule=p.contract()
    tags=rule['eligible'];s=Simulation()
    mark=s.checkpoints[12][0]-500
    d=dict(binding=p.sealed(),capacity={x+y:1 for x in tags for y in ('','_check')},
           bench_start_ns=mark,checks=[],rows=[])
    source=read(root/'k780_inputs.json')['records']
    for section in p.sections(tags):
        s.cp()
        r=source[section[0]['index']]
        for name in tags:
            s.cp();s.t+=31000000;s.cp();s.t+=5000000;s.cp();s.t+=28000000
            d['checks'].append(dict(tag=name,seed=r['seed'],digest=r['digests'],physical=r['digests'],
                lanes=a.k.COUNT,guards=True,stopped=True,selected=r['selected'],count=r['selections']))
        for item in section:
            s.cp();s.t+=500000
            start=s.t-mark
            dt=106000000
            d['rows'].append(dict(**item,count=4,begin=start,end=start+dt,event_ns=dt-10000,wall_ns=dt,
                              selected=4*r['selections'],pre=[399.,50,2800,99,4,400.]))
            s.t+=dt
    s.finish(d)
    return d
class Layout(unittest.TestCase):
    def test_ownership(self):
        q=[b.assignment(b.owners(x)) for x in b.CANDIDATES]
        self.assertEqual({x['mma'] for x in q},{320})
        self.assertEqual(len({x['communication'] for x in q}),16)
        self.assertEqual(len({x['output_map'] for x in q}),1)
        for z in ([-1,6],[1,3],[7,5],[3,8],[5,4],[True,7]):
            self.assertRaises(ValueError,b.assignment,z)
    def test_schedule(self):
        rest=[x for x in b.CANDIDATES if x!=b.CONTROL]
        for count in range(1,16):
            tags=[b.CONTROL,b.OLD,*rest[:count]]
            seq=p.sections(tags)
            n=len(p.labels(tags))
            self.assertEqual(len(seq),8)
            self.assertEqual(len(seq[0]),n*(n+p.PREFIX))
            for arm in p.labels(tags):
                records=[x for x in seq[0] if x['tag']==arm and x['position']>=0]
                self.assertEqual(sorted(x['position'] for x in records),list(range(n)))
                self.assertEqual(sorted(x['previous'] for x in records),sorted(p.labels(tags)))
    def test_falsification(self):
        t=[b.CONTROL,b.OLD,'w04','w06']
        equal=sample(t)
        self.assertEqual(p.score(equal,t,250000000)['retest'],[])
        yes=sample(t,{'w04':1800000})
        self.assertEqual(p.score(yes,t,250000000)['retest'],['w04'])
        self.assertEqual(p.score(yes,t,NS+1)['retest'],[])
        q=sample(t,{'w04':1800000,'same':1850000})
        self.assertEqual(p.score(q,t,250000000)['retest'],[])
        yes[0][0][1]=False
        self.assertRaises(ValueError,p.score,yes,t,250000000)
    def test_budget(self):
        limits.check_time(10,limits.K_LIMIT+9,limits.K_LIMIT)
        for s,e in ((1,0),(0,limits.FP_LIMIT),(limits.GLOBAL-1,limits.GLOBAL)):
            self.assertRaises(ValueError,limits.check_time,s,e,limits.FP_LIMIT)
    @unittest.skipUnless((root/'extra_plan.json').exists(),'no fresh builds')
    def test_replay(self):
        d=fabricated()
        out,doc=a.validate(d)
        self.assertEqual(out['measurements']['retest'],[])
        self.assertEqual(out['measurements'],p.verify(doc))
        for index,key,v in [(4,'tag','no'),(6,'selected',1),(2,'count',3),(0,'event_ns',0),(7,'begin',True)]:
            orig=d['rows'][index][key]
            d['rows'][index][key]=v
            self.assertRaises(ValueError,a.validate,d)
            d['rows'][index][key]=orig
        d['checks'][0]['guards']=False
        self.assertRaises(ValueError,a.validate,d)
if __name__=='__main__':unittest.main()

