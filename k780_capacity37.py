"""Offline boundary and fail-closed tests for the split R36 recorder. No GPU or CUDA calls."""
from pathlib import Path
import json, tempfile, unittest, io, contextlib
from types import SimpleNamespace
from unittest.mock import patch
import k780_run36 as run
from k780_audit36 import OPS, audit, split_valid

def required(tops,ms):
    work=tops*10**9*ms
    unit=OPS*run.BATCH
    return (work+unit-1)//unit*run.BATCH

def free_for(n):
    return run.RESERVE+run.CASE_BUDGET+n*run.STRIDE

class Checks(unittest.TestCase):
    def test_geometry(self):
        self.assertEqual((run.STRIDE,run.BATCH,run.SLOTS),(16744448,4,1200))
        self.assertEqual((required(3352,1500),required(3352,21000)),(72,1008))
        self.assertGreater(required(3352,21000),992)
        self.assertLess(free_for(1200),24*2**30)
        self.assertEqual(run.split_capacity(free_for(1200)),(80,1120))
        self.assertEqual(run.split_capacity(free_for(1104)),(80,1024))
        with self.assertRaises(run.CaptureIncomplete):
            run.split_capacity(free_for(1104)-1)
    def test_adaptive(self):
        for n in range(1104,1241):
            free=free_for(n)+run.STRIDE-1
            nw,nt=run.split_capacity(free)
            self.assertEqual(nw,80)
            self.assertEqual(nt%4,0)
            self.assertGreaterEqual(nt,required(3352,21000)+16)
            self.assertLessEqual(nw+nt,1200)
            self.assertLessEqual(free_for(nw+nt),free)
    def test_addresses(self):
        # Only record virtual integer addresses, never dereference or execute a GPU command.
        for n in (1104,1200):
            nw,nt=run.split_capacity(free_for(n))
            launch=[]
            ptr=SimpleNamespace(value=0)
            def fake(op,*args):
                if op=='cuLaunchKernel':launch.append(ptr.value)
                if op=='cuEventElapsedTime':args[0]._obj.value=80.
            v=SimpleNamespace(call=fake,start=None,end=None,stream=None)
            c=SimpleNamespace(args=[ptr,None],argv=None)
            trial=SimpleNamespace(dev=v,fn={'q5':None},now=lambda:0)
            base=1<<35
            for phase,offset,capacity,used in [('warm',0,nw,72),('timed',nw,nt,1008)]:
                pool=SimpleNamespace(value=base+offset*run.STRIDE)
                for k in range(0,used,4):
                    run.Trial.block(trial,c,'q5',pool,k,capacity,phase)
                self.assertEqual(launch[-used],pool.value+run.PAD)
                self.assertEqual(launch[-1],pool.value+(used-1)*run.STRIDE+run.PAD)
            self.assertEqual(len(launch),1080)
            self.assertEqual(len(set(launch)),1080)
            self.assertTrue(all(b-a>=run.STRIDE for a,b in zip(launch,launch[1:])))
            self.assertLessEqual(launch[-1]+run.WORDS*4+run.PAD,base+n*run.STRIDE)
    def test_no_partial_batch(self):
        for phase,cap in [('warm',80),('timed',1024),('timed',1120)]:
            run.check_batch(phase,cap-4,cap)
            trial=SimpleNamespace(dev=None)
            with self.assertRaises(run.CaptureIncomplete) as raised:
                run.Trial.block(trial,None,'q0',None,cap,cap,phase)
            self.assertEqual(raised.exception.details['requested'],cap+4)
    def test_heldout(self):
        for phase,cap in [('warm',80),('timed',1024),('timed',1120),('allocation',0)]:
            with tempfile.TemporaryDirectory() as scratch,contextlib.redirect_stdout(io.StringIO()):
                trial=object.__new__(run.Trial)
                trial.root=Path(scratch)
                def overflow(_):
                    trial.window=dict(side=0,tag='q0')
                    if phase=='allocation':run.split_capacity(free_for(1104)-1)
                    run.check_batch(phase,cap,cap)
                trial.capture=overflow
                with self.assertRaises(run.CaptureIncomplete):trial.steady(None)
                # No short or long results exist. The auditor must honor the hold first.
                v=audit(trial.root)
                self.assertEqual(v['status'],'capture_incomplete')
                self.assertEqual(v['decision'],'RETEST_HELDOUT')
                self.assertIsNone(v['q5_TOPS'])
                self.assertIsNone(v['performance_pass'])
                self.assertFalse(v['all_done'])
                self.assertEqual(v['window'],dict(side=0,tag='q0'))
    def test_invalid_split(self):
        z=dict(status='complete',initial_free_bytes=free_for(1104),remaining_bytes=run.RESERVE,
               warm_slots=80,timed_slots=1024,slots=1104,warm_batches=18,launches=1008)
        split_valid(z)
        for k,x in (('warm_batches',21),('launches',1028),('slots',1200),
                    ('remaining_bytes',run.RESERVE-1),('status','capture_incomplete')):
            with self.assertRaises(ValueError):split_valid(dict(z,**{k:x}))
    def test_alloc_failure(self):
        with patch.object(run.d,'memory',side_effect=RuntimeError('cuMemAlloc_v2 failed (2): OOM')):
            with self.assertRaises(run.CaptureIncomplete):run.reserve(None,None,80)
        with patch.object(run.d,'memory',side_effect=RuntimeError('unrelated error')):
            with self.assertRaisesRegex(RuntimeError,'unrelated error'):run.reserve(None,None,80)

def main():
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    out=dict(scope='offline capacity regression only',device_launches=0,tests=result.testsRun,
             target_TOPS=3352,ops_per_launch=OPS,stride_bytes=run.STRIDE,
             minimum_needed=dict(warm=required(3352,1500),timed=required(3352,21000)),
             cases=[dict(slots=n,output_bytes=n*run.STRIDE,required_free_bytes=free_for(n),
                         warm_slots=run.split_capacity(free_for(n))[0],timed_slots=run.split_capacity(free_for(n))[1])
                    for n in [1104,1200]],reserve_bytes=run.RESERVE,case_allowance=run.CASE_BUDGET,
             overflow=dict(status='capture_incomplete',decision='RETEST_HELDOUT',performance_pass=None))
    path=Path(__file__).resolve().parent/'r36'/'capacity37.json'
    if path.exists():
        if out!=json.loads(path.read_bytes()):raise ValueError('capacity record mismatch')
    else:
        with path.open('x',encoding='utf8',newline='\n') as f:json.dump(out,f,indent=2);f.write('\n')
if __name__=='__main__':main()
