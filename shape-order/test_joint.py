"""CPU tests. The device.Work.run test uses a fake driver, no CUDA context."""
import argparse
from copy import deepcopy
import ctypes as ct
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HOME=Path(__file__).resolve().parent
sys.path.insert(0,str(HOME))
import joint as j
import test_screen as original

MS=10**6


def fixture(header,cost):
    d=dict(**header,complete=True,seen=True,final_check=True,after_release=True,device_capacity=j.s.CAPS.copy(),
           rows=[],checkpoints=[],samples=[],rechecks=[])
    tick=0
    last=-10**9
    def guard(force=False):
        nonlocal tick,last
        tick+=1000
        due=force or tick-last>=205*MS
        cursor=len(d['samples'])
        d['checkpoints'].append([tick,cursor if due else -1])
        if due:
            last=tick
            idle=cursor<12
            d['samples'].append(dict(start_ns=tick,e0_ns=tick+50,e1_ns=tick+150,sample_ns=tick+2000,
                delta_mJ=max(0,tick-12*10**9)*390//MS,W=40 if idle else 390,limit=400.,enforced=400.,
                C=48,util=1 if idle else 99,clock=2750,flags=0,external=0.,compute=0.,new_mixed=0,retry_bad=0))
        tick+=2000
    for _ in range(12):
        tick+=10**9
        guard(True)
    guard(True)
    jobs=j.design()
    for pos,(phase,i,direction,k,n) in enumerate(jobs):
        tick+=100
        first=tick
        guard()
        begin=tick+200
        ms=30
        if phase=='score':
            ms+=cost((pos-14)%90,i,k,jobs[pos-2][3],jobs[pos-1][3])
        end=tick=begin+ms*MS
        guard()
        a=tick+1000
        b=a+2*MS
        tick=b+MS
        d['rows'].append(dict(phase=phase,index=i,side=direction,tag=k,count=n,include_start=first,
            begin_ns=begin,end_ns=end,checked_ns=tick,ms=float(ms),event_ns=ms*MS,wall_ns=ms*MS,words=j.WORDS,
            errors=0,boundaries=True,copy_start_ns=a,copy_end_ns=b,copy_bytes=j.STRIDE))
    guard(True)
    guard(True)
    d['end_ns']=tick+1000
    return d


def compare(cost):
    out=j.audit(fixture(header,cost),header)
    if out['status']!='simulation' or out['qualification'] is not None:
        raise ValueError('scope')
    return out['comparisons']


class Tests(unittest.TestCase):
    def test_counts(self):
        jobs=j.design()
        self.assertEqual(len(jobs)*j.WORDS,6074695680)
        self.assertEqual(sum(j.s.OPS for r in jobs if r[0]=='score'),47103078133923840)
        self.assertEqual(j.digest(j.encoded(jobs)),'1d4ea16cbefe5c83c7797c7f25b5bc5e6880d416b75ad76618f3b7448761df0d')

    def test_old_counterexample(self):
        for i,d in j.STRATA:
            old=j.s.design()
            affected=[t for p,(phase,a,b,t,_) in enumerate(old) if phase=='score' and (a,b)==(i,d)
                      and (old[p-2][3],old[p-1][3])==('r2','q0')]
            self.assertEqual(affected,['r2'])
        for pair in compare(lambda p,i,k,x,y:8*int((x,y)==('r2','q0'))):
            for layer in pair['layers']:
                self.assertEqual(set(layer['ratio'].values()),{1})

    def test_additive(self):
        def cost(p,i,k,x,y):
            return (3*j.ALL.index(x)+2*j.ALL.index(y)+i)%9+(p%15)//2
        for pair in compare(cost):
            for layer in pair['layers']:
                self.assertEqual(set(layer['ratio'].values()),{1})
        for pair in compare(lambda p,i,k,x,y:cost(p,i,k,x,y)+p%9):
            self.assertEqual(set(pair['remaining'].values()),{1})
        for pair in compare(lambda p,i,k,x,y:cost(p,i,k,x,y)-2*int(k=='s2')):
            self.assertEqual(pair['positive_all'],pair['test']=='s2')

    def test_interaction_limit(self):
        # The condition involves older label and position, never current label.
        pair=compare(lambda p,i,k,x,y:8*int(x=='r2' and p%15 in (8,10)))[0]
        self.assertEqual((pair['base'],pair['test']),('r2','s2'))
        self.assertTrue(pair['positive_all'])
        for item in pair['layers']:
            self.assertEqual(item['ratio']['wall_ns'],218/210)
            self.assertEqual(item['ratio']['event_ns'],218/210)

    def test_original_readback_gap(self):
        # Retain a regression for the earlier receipt schema.
        d=original.fixture(parent,False)
        self.assertEqual(j.legacy(d,parent)['status'],'simulation')
        for pos,row in enumerate(d['rows']):
            if row['phase']=='score' and row['tag']=='s2':
                row['checked_ns']=j.guard_end(d,14+2*pos)
        pair=j.s.audit(d,parent)['comparisons'][0]
        self.assertEqual(pair['pooled']['wall_ns'],1)
        self.assertGreater(pair['pooled']['inclusive_ns'],1.08)
        self.assertRaisesRegex(ValueError,'legacy guard boundary',j.legacy,d,parent)

    def test_receipt(self):
        d=fixture(header,lambda *args:0)
        j.audit(d,header)
        # Exercise both a sampled and a skipped post-launch check.
        for sampled in (False,True):
            pos=next(n for n,r in enumerate(d['rows']) if r['phase']=='score' and
                     (d['checkpoints'][14+2*n][1]>=0)==sampled)
            z=d['rows'][pos]
            for key,val in [('copy_start_ns',j.guard_end(d,14+2*pos)),('copy_bytes',4*j.WORDS),
                            ('copy_end_ns',z['copy_start_ns']),('checked_ns',z['copy_end_ns']),
                            ('errors',1),('ms',float('nan')),('count',True),('words',0),('boundaries',False),
                            ('tag','q0'),('copy_end_ns',z['checked_ns']+1),('event_ns',0)]:
                with self.subTest(sampled=sampled,field=key),self.assertRaises(ValueError):
                    with patch.dict(z,{key:val}):
                        j.audit(d,header)
        for i,change in enumerate([
            lambda x:x['rows'].pop(),lambda x:x['rows'].__setitem__(17,x['rows'][19]),
            lambda x:x['checkpoints'].pop(),lambda x:x.update(complete=False),
            lambda x:x.update(qualification=True),lambda x:x.update(synthetic=False),
            lambda x:x.update(schedule='wrong'),lambda x:x['device_capacity'].update(s2=3),
            lambda x:x['samples'][16].update(C=63),lambda x:x['samples'][17].update(limit=401.),
            lambda x:x['samples'][19].update(compute=1.)]):
            clone=deepcopy(d)
            change(clone)
            with self.subTest(change=i),self.assertRaises(ValueError):
                j.audit(clone,header)

    def test_dispatch(self):
        import device
        import numpy as np
        # Bypass __init__. Calls go to this stub and use host memory only.
        runner=device.Work.__new__(device.Work)
        runner.np=np
        runner.arms=arms
        runner.watch=SimpleNamespace(t0=j.now(),guard=lambda:None)
        runner.fs={k:object() for k in arms}
        runner.host=np.empty(j.STRIDE,dtype='u1')
        runner.out=device.U(777)
        runner.stream=runner.start=runner.stop=object()
        runner.ins=[[[device.U(0)]*4 for _ in range(4)]]
        runner.gold=[np.zeros(j.WORDS,dtype='<u4')]
        def fake(key,*args):
            if key=='cuEventElapsedTime':
                ct.cast(args[0],ct.POINTER(ct.c_float))[0]=1.
            elif key=='cuMemcpyDtoH_v2':
                a=runner.host
                a.fill(0x96)
                a[device.PAD:-device.PAD]=0
                if fault=='result':
                    a[device.PAD+4]=1
                if fault=='boundary':
                    a[-1]=0
            elif key not in ('cuMemsetD8Async','cuStreamSynchronize','cuEventRecord','cuLaunchKernel'):
                raise AssertionError(key)
        runner.cu=fake
        item=('layout',0,-1,'s2',1)
        fault=None
        row=j.dispatch(helper,runner,item)
        self.assertEqual(row['copy_bytes'],16744448)
        for fault in ('result','boundary'):
            with self.assertRaises(ValueError):
                j.dispatch(helper,runner,item)
            self.assertIs(runner.cu,fake)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    cli.add_argument('--base',type=Path,default=HOME.parent)
    args=cli.parse_args()
    _,helper,arms,header=j.context(args.base.resolve(),args.release.resolve())
    header=dict(header,synthetic=True)
    _,_,_,parent=j.s.context(args.base.resolve(),args.release.resolve())
    parent=dict(parent,synthetic=True)
    unittest.main(argv=[sys.argv[0]])
