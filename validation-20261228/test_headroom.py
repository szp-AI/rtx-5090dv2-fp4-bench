"""Purely hypothetical event-by-event recovery scenarios."""
import sys,random,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import prl_headroom as m
def cases():
    r=random.Random(2035)
    for j in range(240):
        events=[]
        for t in sorted(r.choices(range(53),k=1+j%35)):
            kind=r.choice(('ok','closed','error','invalid','stale'))
            events.append([t,kind,None if kind in ('closed','error') else r.randrange(53000),None])
        times=sorted(r.choices(range(53),k=j%15))
        mid=j%53
        raw=[dict(outcomes=[e for e in events if e[0]<mid],jobs=[x for x in times if x<mid]),
             dict(outcomes=[e for e in events if e[0]>=mid],jobs=[x for x in times if x>=mid])]
        l,rhs=r.randrange(6),r.randrange(34,53)
        yield raw,l,rhs,m.collect(raw,l,rhs)
class Reply(unittest.TestCase):
    def test_collect(self):
        for raw,a,b,x in cases():
            jobs=[u for p in raw for u in p['jobs'] if a<u<=b]
            replies=[q for p in raw for q in p['outcomes'] if a<q[0]<=b]
            self.assertEqual(sum(x['outcomes']),len(replies))
            self.assertEqual(x['job_count'],len(jobs))
            self.assertEqual(x['ok_ms']+x['other_ms'],sum(t[2] or 0 for t in replies))
            self.assertEqual(x['restart_credit_s'],sum(1+min([b]+[j for j in jobs if j>t])-t for t,k,z,w in replies if z is None))
    def test_alignment(self):
        raw=[dict(jobs=[1,2,5,5,9,12],outcomes=[(1,'ok',400,0),(2,'closed',None,None),
            (2,'closed',None,None),(4,'ok',500,0),(5,'error',None,None),(10,'stale',7,0)])]
        x=m.collect(raw,1,10)
        self.assertEqual(x,dict(outcomes=[1,1,3],ok_ms=500,other_ms=7,restart_credit_s=13,job_count=4))
        raw[0]['outcomes'][1]=(2,'ok',None,0)
        self.assertRaises(ValueError,m.collect,raw,1,10)
    def test_credit(self):
        x=dict(day=[86400,100,7,1,2,3,12,13,86375,108000,1],outcomes=[100,8,3],
               ok_ms=12345,other_ms=1655,restart_credit_s=4,job_count=90)
        r=m.scenario(x)
        self.assertEqual(r['confirmed'],99)
        self.assertEqual(r['credited_ms'],43000)
        self.assertAlmostEqual(r['credited_at_goal_th'],r['all_replies_th']+43*400/86400)
        self.assertAlmostEqual(r['extra_second_per_job_th'],r['all_replies_th']+133*400/86400)
        self.assertAlmostEqual(400,r['credited_at_goal_th']+r['additional_s_per_job']*90*400/86400)
        for k,v in [('job_count',0),('ok_ms',True),('other_ms',-1),('outcomes',[100,9,3]),('restart_credit_s',1)]:
            self.assertRaises(ValueError,m.scenario,dict(x,**{k:v}))
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:print(json.dumps(list(cases()),separators=(',',':')))
    else:unittest.main()

