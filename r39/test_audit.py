"""Mutation tests for the offline reader. No hardware access."""
from pathlib import Path
import sys,unittest,copy
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import audit_full as a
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
