"""Synthetic full-day regression. Reads no production data."""
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_joint as j
from test_joint import c, EPOCH, LEFT, L, R, one, project, session

H = c.HZ
HITS = [80 + 22*i for i in range(3837)]


class CrossCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.review=c.rt.upstream()
        cls.node=j.Joint().run_node

    def compare(self,a,b,steps=(),rich=False,reject=None):
        series,clock=project(b)
        clock['steps']=list(steps)
        if rich:
            for part,row in zip(b['parts'],series,strict=True):
                row['latency_ms']=[e[2] for e in part['outcomes'] if e[1] not in ('closed','error')]
                row['reasons']=['other' if e[1]=='error' else 'closed' for e in part['outcomes']
                                if e[1] in ('closed','error')]
        self.review.Log(a)
        self.review.Log(b)
        c.validate_series(series)
        args=(a,EPOCH,series,clock,LEFT,c.DAY,self.review)
        if reject:
            with self.subTest(path='Node'):
                self.node(a,series,clock,reject=reject)
            with self.subTest(path='Python'):
                self.assertRaises(ValueError,c.compare,*args)
            return
        day=c.compare(*args)
        other=self.node(a,series,clock,day)
        for key in ('accepted','supported','hourly','clock_status','clock_sensitivity',
                    'sessions','common_reports','pool_verified','qualified'):
            self.assertEqual(day[key],other[key],key)
        return day

    def both(self,a,b,**opts):
        for x,y in ((a,b),(b,a)):
            with self.subTest(swapped=x is b):
                self.compare(x,y,**opts)

    def test_reversed_common_tail(self):
        # Both counters include both tied lines. Each projection on its own
        # has a valid joint cut. The two event orders cannot both be true.
        a=one(HITS+[R+120])
        p=a['parts'][0]
        p['outcomes'].append([R+120,'invalid',20,None])
        p['reports'][-1][3]=1
        b=deepcopy(a)
        events=b['parts'][0]['outcomes']
        events[-2:]=events[-2:][::-1]
        self.both(a,b,reject='open snapshot conflict')

    def test_append_or_conflict(self):
        old=one([L+3])
        newer=deepcopy(old)
        p=newer['parts'][0]
        p['outcomes'].append([R+120,'ok',19,None])
        self.both(old,newer,rich=True)
        # Missing earlier event. New end stamps can differ but no line
        # can be inserted before the last stamp of the other snapshot.
        changed=deepcopy(old)
        changed['parts'][0]['last']+=1
        self.both(changed,newer,reject='open snapshot conflict')
        # Both event streams agree, but fewer reports and more outcomes
        # cannot coexist in an append-only history.
        other=deepcopy(newer)
        other['parts'][0]['reports'].pop()
        self.both(old,other,reject='open snapshot conflict')
        mismatch=deepcopy(newer)
        mismatch['parts'][0]['outcomes'][-1][2]+=1
        self.both(newer,mismatch,rich=True,reject='event latency')
        self.both(newer,mismatch,rich=False)

    def test_clock_ticks_and_range(self):
        d=one([L,L+1,L+2,R-3,R-2,R-1,R,R+1,R+2])
        for jump in (-15588512,-15588511,-1,0,1,H-1,H,H+1):
            with self.subTest(ticks=jump):
                result=self.compare(d,d,[(90*H,90*H+jump)])
                self.assertEqual(result['clock_status'],'conditional')
                detail=result['clock_sensitivity']
                self.assertEqual(detail['same_labels_minimum'],3837+int(jump < -15588511))
                events=d['parts'][0]['outcomes']
                counts=[sum((L+x)*H<t*H<=(R+y)*H+jump for t,*_ in events)
                        for x in (-1,0,1) for y in (-1,0,1)]
                self.assertEqual(detail['elapsed_receipt_range'],[min(counts),max(counts)])
                self.assertEqual(result['supported'],6)

    def test_order_and_status(self):
        d=one([L+100,L+105])
        for steps,status in [
            ([(100,104),(110,100),(104,110)],'unreachable_label'),
            ([(100,104),(110,100),(106,112)],'conditional'),
            ([(0,2)],'boundary_or_coverage'),
            ([(86397,86401)],'boundary_or_coverage')]:
            with self.subTest(steps=steps):
                result=self.compare(d,d,[(x*H,y*H) for x,y in steps])
                self.assertEqual(result['clock_status'],status)
                self.assertEqual(result['accepted'],2)
        d=one([L+2])
        d['parts'][0]['jobs'].append(L+101)
        self.assertEqual(self.compare(d,d,[(100*H,103*H)])['clock_status'],'unreachable_label')
        short=deepcopy(d)
        short['parts'][0]['reports']=short['parts'][0]['reports'][:-2]
        short['parts'][0]['last']=R
        self.assertEqual(self.compare(short,d)['clock_status'],'no_padding')

    def test_disagreement_only_at_excluded_left(self):
        d=one([])
        d['parts']=[session(0,L,L,L,[]),session(L,R+120,L+60,R+120,[L+1])]
        other=deepcopy(d)
        other['parts'][0]['outcomes'].append([L,'stale',23,None])
        for a,b in ((d,other),(other,d)):
            result=self.compare(a,b)
            self.assertEqual(result['clock_status'],'padding_disagreement')
            self.assertIsNone(result['clock_sensitivity'])
            self.assertEqual((result['accepted'],result['stale']),(1,0))

    def test_reverse_traversal(self):
        # Embed every 5-second path strictly inside the day. The independent
        # oracle enumerates ordered subsequences of the explicit clock trace.
        # Run the Node functions unchanged without executing the file CLI.
        from test_order_clock import paths, masks
        tests=[]
        for n in range(4):
            for path in paths(n):
                _,valid=masks(path)
                tests.append([path,sorted(valid)])
        src=(Path(__file__).parent/'fixed_check.cjs').read_text(encoding='utf8')
        boundary='\ntry {\n  const args = process.argv.slice(2);'
        self.assertEqual(src.count(boundary),1)
        program=src.split(boundary)[0]+'\nconst cases='+json.dumps(tests)+r"""
let matches=0, possible=0;
for (const [path,truth] of cases) {
  const steps=path.map(pair=>pair.map(v=>(v+100)*TICKS));
  const z=timeline({steps,span_ticks:(DAY+120)*TICKS},0,0,DAY);
  need(z && z.elapsed===BigInt(DAY*TICKS+steps.reduce((n,[a,b])=>n+a-b,0)),'duration');
  for(let m=0;m<32;m++){
    const subset=[100,101,102,103,104].filter((_,j)=>m&(1<<j));
    const ok=z.reachable(subset);
    need(ok===truth.includes(m),'visit order');
    matches++;
    if(ok) possible++;
  }
}
console.log(matches,possible);
"""
        result=subprocess.check_output(['node','--permission','-'],input=program,
                                       text=True,timeout=30)
        self.assertEqual(result.strip(),'105632 89316')

    def test_corrupt_clock_result(self):
        d=one(HITS)
        s,m=project(d)
        m['steps']=[[100*H,97*H]]
        result=c.compare(d,EPOCH,s,m,LEFT,c.DAY,self.review)
        self.assertEqual(result['clock_sensitivity']['same_labels_minimum'],3838)
        self.assertEqual(result['supported'],3837)
        for key,value in [('same_labels_minimum',3837),('calibrated',True),
                          ('elapsed_receipt_range',[3837,3838]),('missing',None),
                          ('status','unreachable_label')]:
            bad=deepcopy(result)
            if key=='status':
                bad['clock_status']=value
            elif key=='missing':
                del bad['clock_sensitivity']
            else:
                bad['clock_sensitivity'][key]=value
            with self.subTest(field=key):
                self.node(d,s,m,bad,'clock disagreement')


if __name__=='__main__':
    unittest.main()
