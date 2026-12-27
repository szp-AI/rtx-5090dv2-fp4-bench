"""Mutation tests for the offline reader. No hardware access."""
from pathlib import Path
import sys,unittest,copy
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import audit_full as a
import intervals as t
from aligned_trial import Stamp
GOOD=a.load(ROOT/'hot02.json.gz')
OLD=a.load(ROOT/'hot01.json.gz')
class Replay(unittest.TestCase):
    def test_replay(self):
        r=a.replay(GOOD)
        self.assertEqual((r['steady_launches'],r['steady_selected'],r['digest_lanes']),
                         (3168,19008,12533760))
        self.assertAlmostEqual(r['relative_pct'],-.0804723754,places=8)
        self.assertTrue(-.1<r['relative_pct']<0)
    def test_discard(self):
        with self.assertRaises(ValueError):a.replay(OLD)
        for k,v in [('complete',True),('reason',''),('windows',GOOD['windows']),('checks',[])]:
            with self.assertRaises(ValueError):a.discarded(dict(OLD,**{k:v}),GOOD)
    def test_old_dual_origin_counterexample(self):
        s=GOOD['samples']
        end=GOOD['windows'][-1]['stop_ns']
        self.assertEqual((len(s),s[276][0],s[11][0],end),(315,95719,12125,95416748900))
        self.assertGreater(s[276][0]*1000000,end)
        self.assertEqual(end-(s[276][0]-s[11][0])*1000000,11822748900)
        for trim in (1,2,38,39,113):
            with self.assertRaises(ValueError):a.replay(dict(GOOD,samples=s[:-trim]))
    def test_archive_seal(self):
        r=a.replay(GOOD)
        self.assertIsNone(r['observation']['bracketed'])
        self.assertIsNone(r['observation']['continuous_exclusivity'])
        s=copy.deepcopy(GOOD['samples'])
        s[-2][1]['W']-=.01
        with self.assertRaises(ValueError):a.replay(dict(GOOD,samples=s))
        with self.assertRaises(ValueError):a.replay(dict(GOOD,clock_trace={}))
    def test_two_endpoints(self):
        r=a.replay(GOOD)['endpoints']
        self.assertEqual((r['ranking']['wall'][0],r['ranking']['verified'][0]),('r29both','r26p4'))
        self.assertEqual(r['screen']['r29both']['after_verified_ns'],7691800)
        self.assertEqual(r['screen']['upstream']['after_verified_ns'],12321500)
        for metric in ['event_TMACs','verified_TMACs','wall_TMACs']:
            self.assertGreater(r['steady']['upstream'][metric],r['steady']['r29both'][metric])
    def test_clock_wrapper(self):
        z=Stamp();rows=[]
        # A no-work simulated callback may take less than a real clock tick.
        # Exercise acceptance on a fixed sequence, never add time to a real sample.
        z.now=iter(range(0,2000000,10000)).__next__
        def simulated(force):
            if not force:return None
            rows.append([0,{}])
            return {}
        z.call(rows,simulated,False)
        self.assertFalse(z.trace['spans'])
        for i in range(12):z.call(rows,simulated,True)
        z.trace['idle_done_ns']=z.now()
        z.trace['origin_ns']=z.now()
        x=z.now()-z.trace['origin_ns']
        for i in range(11):z.call(rows,simulated,True)
        y=z.now()-z.trace['origin_ns']
        z.call(rows,simulated,True)
        d=dict(complete=True,samples=rows,windows=[dict(start_ns=x,stop_ns=y)],rechecks=[],seen=True)
        z.attach(d)
        self.assertTrue(t.inspect(d)['bracketed'])
        self.assertIsNone(t.inspect(d)['continuous_exclusivity'])
        for key in ['origin_ns','idle_done_ns','script','receipt','basis']:
            c=copy.deepcopy(d);c['clock_trace'][key]=0
            with self.assertRaises(ValueError):t.inspect(c)
        for key in ['samples','spans','both','late','gap','overlap']:
            c=copy.deepcopy(d);trace=c['clock_trace']
            if key in ('samples','both'):c['samples'].pop()
            if key in ('spans','both'):trace['spans'].pop()
            if key=='late':c['windows'][0]['stop_ns']+=10**9
            if key=='gap':trace['spans'][-1][1]+=2*10**9
            if key=='overlap':trace['spans'][-1][0]=trace['spans'][-2][0]
            trace['receipt']=t.trace_hash(c,trace)
            with self.assertRaises(ValueError):t.inspect(c)
    def test_guard_rejects_no_forward_progress(self):
        for pair in ([100,100],[100,99]):
            z=Stamp();rows=[]
            z.now=iter(pair).__next__
            def simulated(force):
                rows.append([0,{}])
                return {}
            with self.assertRaisesRegex(ValueError,'guard capture'):
                z.call(rows,simulated,True)
            self.assertFalse(z.trace['spans'])
    def test_guard_rejects_missing_and_duplicate_samples(self):
        for n,value in [(0,{}),(1,None),(2,{})]:
            z=Stamp();rows=[]
            z.now=iter([100,200]).__next__
            def simulated(force):
                rows.extend([[0,{}] for _ in range(n)])
                return value
            with self.assertRaises(ValueError):
                z.call(rows,simulated,True)
            self.assertFalse(z.trace['spans'])
def mutation(path,value):
    def test(self):
        doc=copy.deepcopy(GOOD);p=doc
        for name in path[:-1]:p=p[name]
        self.assertNotEqual(p[path[-1]],value)
        p[path[-1]]=value
        with self.assertRaises(ValueError):a.replay(doc)
    return test
for i,(path,value) in enumerate([
    (['complete'],False),(['scored'],True),(['macs_per_launch'],1),(['group'],8),
    (['code','full_trial.py'],'bad'),(['winner'],'r32map'),(['aliases'],{}),
    (['images','upstream','sites','IMMA'],479),(['images','r26p4','loads'],1),
    (['images','r32map','registers'],253),(['images','r29both','resident_ctas'],2),
    (['inputs',1,'seed'],5),(['inputs',3,'selections'],0),(['inputs',2,'imma'],0),
    (['inputs',0,'digests'],'0'*64),(['checks',6,'physical'],GOOD['checks'][6]['digest']),
    (['checks',8,'selected'],'a'*64),(['checks',14,'guards'],False),
    (['checks',15,'stopped'],False),(['checks',17,'seed'],1),
    (['seen'],False),(['samples',4,1,'C'],66),(['samples',9,1,'other_compute'],1),
    (['samples',38,1,'limit'],410),(['samples',30,1,'flags'],64),
    (['rechecks',1,'wait_ns'],360000000),(['rechecks',0,'compute_after'],.8),
    (['windows',2,'side'],2),(['windows',29,'energy_mJ'],6000000),
    (['windows',31,'start_ns'],0),(['windows',34,'phase'],'steady'),
    (['windows',35,'launches'],800),(['windows',35,'tag'],'r29both'),
    (['windows',35,'batches',30,2],0),(['windows',33,'batches',10,4],0),
    (['windows',29,'batches',-1,1],1),(['windows',5,'batches',0,3,0],0),
    (['windows',32,'post',5],410),(['windows',31,'batches',10,3,1],63),
    (['windows',29,'stop_ns'],200000000000),(['windows',27,'seed'],1)]):
    setattr(Replay,'test_corrupt_%02d'%i,mutation(path,value))
if __name__=='__main__':unittest.main(verbosity=1)
