"""CPU only. Simulate dispatch, monitor cadence and malformed short receipts."""
import argparse
from copy import deepcopy
from pathlib import Path
import ctypes
import sys
import unittest
from unittest.mock import patch

HOME=Path(__file__).resolve().parent
sys.path.insert(0,str(HOME))
import screen as s


class Dummy:
    def __init__(self):
        self.fs={name:object() for name in s.ALL}
        self.calls=0
        self.wrong=False

    def cu(self,key,*args):
        if key=='cuEventElapsedTime':
            ctypes.cast(args[0],ctypes.POINTER(ctypes.c_float))[0]=124.
        elif key=='cuLaunchKernel':
            self.calls+=1

    def run(self,phase,index,side,tag,count):
        for _ in range(count):
            self.cu('cuLaunchKernel',self.fs[tag],510,1,1,64 if self.wrong else 128,1,1,0,None,None,None)
        self.cu('cuEventElapsedTime',ctypes.byref(ctypes.c_float()),None,None)
        return dict(count=count)


def fixture(header,gain):
    d=dict(**header,complete=True,rows=[],device_capacity=s.CAPS.copy(),seen=True,final_check=True,
           after_release=True,samples=[],checkpoints=[],rechecks=[])
    tick=0
    sample=-10**9
    def guard(force=False):
        nonlocal tick,sample
        tick+=1000
        j=len(d['samples'])
        due=force or tick-sample>=205_000_000
        d['checkpoints'].append([tick,j if due else -1])
        if not due:
            return
        sample=tick
        d['samples'].append(dict(W=40 if j<12 else 390,limit=400.,enforced=400.,C=48,
            util=1 if j<12 else 99,clock=2800,flags=0,external=0.,compute=0.,new_mixed=0,retry_bad=0,
            start_ns=tick,e0_ns=tick+100,e1_ns=tick+120,sample_ns=tick+2000,
            delta_mJ=max(0,tick-12_000_000_000)*390//1000000))
        tick+=2000
    for _ in range(12):
        tick+=10**9
        guard(True)
    guard(True)
    before=previous=None
    for j,(phase,index,side,tag,count) in enumerate(s.plan()):
        tick+=100
        first=tick
        guard()
        begin=tick+100
        # Fixed position trend, input offset, and cost of following q0.
        ms=(30+(j%9)*2+index+int(previous=='q0')+8*int(previous=='s2')
            +7*int(before=='s2')-4*int(tag=='s2' and gain))
        end=tick=begin+ms*1000000
        guard()
        tick+=4000000
        d['rows'].append(dict(index=index,side=side,phase=phase,tag=tag,count=count,words=s.WORDS*count,
             errors=0,boundaries=True,include_start=first,begin_ns=begin,end_ns=end,checked_ns=tick,
             wall_ns=end-begin,event_ns=end-begin,ms=float(ms)))
        before,previous=previous,tag
    guard(True)
    guard(True)
    d['end_ns']=tick+100
    return d


class Checks(unittest.TestCase):
    def test_budget(self):
        jobs=s.design()
        self.assertEqual(sum(n for p,i,d,k,n in jobs if p=='score'),672)
        self.assertEqual(sum(n for p,i,d,k,n in jobs if p=='lead'),96)
        self.assertEqual(sum(n for p,i,d,k,n in jobs if p=='prime'),96)
        self.assertEqual(sum(n for p,i,d,k,n in jobs if p in ('layout','warm')),14)
        self.assertEqual(510*128*64*65536*128*2,s.OPS)
        self.assertEqual(len(jobs)*2+15,1771)

    def test_dispatch(self):
        w=Dummy()
        for item in s.plan():
            self.assertEqual(helper.launch(w,item),dict(count=item[-1],ms=124.))
        self.assertEqual(w.calls,878)
        w.wrong=True
        with self.assertRaises(ValueError):
            helper.launch(w,next(s.plan()))

    def test_mirror(self):
        for gain in (False,True):
            report=s.audit(fixture(header,gain),header)
            self.assertEqual(report['status'],'simulation')
            self.assertIsNone(report['qualification'])
            self.assertEqual(len(report['comparisons']),7)
            for pair in report['comparisons']:
                self.assertEqual(len(pair['layers']),16)
                for key in ('first_two','remaining','pooled'):
                    self.assertEqual(pair[key]['wall_ns']>1,gain and pair['test']=='s2')
                for x in pair['layers']:
                    self.assertEqual(x['ratio']['wall_ns']>1,gain and pair['test']=='s2')
                    self.assertEqual(x['ratio']['wall_ns'],x['ratio']['event_ns'])
                    if not gain:
                        self.assertEqual(x['ratio']['wall_ns'],1)

    def test_carryover(self):
        # CPU counterexample. Identical intrinsic cost, single predecessor effect.
        def times(permutation):
            spent=dict.fromkeys(s.TAGS,0)
            for j in range(6):
                prior='q0'
                for x in permutation:
                    k=s.TAGS[(x+j)%6]
                    spent[k]+=30+8*int(prior=='s2')
                    prior=k
            return spent
        old=times((0,1,5,2,4,3))
        self.assertEqual(old['s2'],180)
        self.assertEqual({old[k] for k in s.TAGS if k!='s2'},{188})
        self.assertEqual(set(times((0,1,5,5,2,4,3)).values()),{218})
        for side in (0,1):
            for k in s.TAGS:
                for lag in (1,2):
                    actual=[([row[0],'q0']+row)[i+2-lag] for row in s.sequences(side)
                            for i,v in enumerate(row) if v==k]
                    self.assertCountEqual(actual,s.ALL)
        # Adding only a self-transition leaves a second-lag imbalance.
        blocks=[[s.TAGS[(j+k)%6] for k in (0,1,5,5,2,4,3)] for j in range(6)]
        previous='s8'
        penalties=dict.fromkeys(s.TAGS,0)
        for seq in blocks:
            for k,v in enumerate(seq):
                penalties[v]+=int(([previous,'q0']+seq)[k]=='s2')
            previous=seq[-1]
        self.assertEqual([penalties[k] for k in ('r2','s2')],[2,0])

    def test_reversal(self):
        with patch.object(s,'sequences',return_value=[list(s.TAGS)]*6):
            with self.assertRaises(ValueError):
                s.design()

    def test_joint_limit(self):
        # A joint (r2, q0) penalty singles out r2 across all 16 layers.
        jobs=s.design()
        for i,d in s.STRATA:
            affected=[k for j,(phase,index,side,k,n) in enumerate(jobs)
                      if phase=='score' and (index,side)==(i,d) and
                      (jobs[j-2][3],jobs[j-1][3])==('r2','q0')]
            self.assertEqual(affected,['r2'])

    def test_faults(self):
        d=fixture(header,False)
        for key,x in [('phase','lead'),('index',5),('side',True),('count',0),('tag','q0'),('boundaries',False),
                      ('errors',1),('words',1),('ms',float('nan')),('event_ns',1),('include_start',10**11),
                      ('checked_ns',0),('wall_ns',1)]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                copy=deepcopy(d)
                copy['rows'][-1][key]=x
                s.audit(copy,header)
        for i,change in enumerate([
            lambda z:z['device_capacity'].update(s2=3),lambda z:z.update(synthetic=False),
            lambda z:z['images'].update(r2='wrong'),lambda z:z.update(complete=False),
            lambda z:z['samples'][-2].update(C=63),lambda z:z['samples'][5].update(limit=399.),
            lambda z:z['samples'][20].update(compute=1.),lambda z:z['checkpoints'].pop(),
            lambda z:z['rows'].pop(),lambda z:z['rows'].append(z['rows'][-1]),
            lambda z:z.update(qualification=True),lambda z:z.update(exception_type='fault')]):
            with self.subTest(change=i),self.assertRaises(ValueError):
                copy=deepcopy(d)
                change(copy)
                s.audit(copy,header)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    cli.add_argument('--base',type=Path,default=HOME.parent)
    args=cli.parse_args()
    _,helper,_,header=s.context(args.base.resolve(),args.release.resolve())
    header=dict(header,synthetic=True)
    unittest.main(argv=[sys.argv[0]])
