"""Host-only. The R61 call sequence runs on an in-memory driver substitute."""
import argparse
import ctypes as ct
from pathlib import Path
import sys
from time import perf_counter_ns
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from return_witness import observe, validate, need


def reject(fn,reason):
    try:
        fn()
    except (ValueError,RuntimeError) as exc:
        need(reason in str(exc),'wrong rejection')
        return
    raise AssertionError('fault passed')


def test(root,refs):
    import numpy as np
    sys.path.insert(0,str(root/'occupancy'))
    import residency as trial
    plan = trial.checks(root)
    import device
    import preflight
    need(Path(device.__file__).resolve()==root/'r61'/'device.py','reviewed Work.run')
    inputs,mat = preflight.replay(refs,root/'r61'/'host.json')
    need(plan==inputs and device.STRIDE==16_744_448,'frozen inputs')
    w = object.__new__(device.Work)  # Bypass the constructor. Never load the driver.
    trace = []
    def guard():
        trace.append(('guard',perf_counter_ns()-w.watch.t0))
    w.watch = SimpleNamespace(t0=perf_counter_ns(),guard=guard)
    w.np,w.fs,w.arms = np,{trial.NAME:object()},plan['arms']
    w.host = np.empty(device.STRIDE,'u1')
    w.gold = [y.view('<u4').reshape(-1) for _,y,_ in mat]
    w.stream,w.start,w.stop,w.out = object(),object(),object(),ct.c_size_t(1)
    w.ins = [[ [ct.c_size_t(k) for k in range(4)] for _ in range(4)] for _ in mat]
    bad = None

    def driver(name,*args):
        trace.append((name,perf_counter_ns()-w.watch.t0))
        if name=='cuLaunchKernel':
            need(args[7]==entry[6]*1024,'reservation changed')
        if name=='cuEventElapsedTime':
            ct.cast(args[0],ct.POINTER(ct.c_float))[0]=30.0
        if name=='cuMemcpyDtoH_v2':
            if bad=='copy':
                raise ValueError('copy failure')
            w.host.fill(0x96)
            w.host[device.PAD:-device.PAD].view('<u4')[:] = w.gold[entry[1]]
            if type(bad) is int:
                w.host[bad] ^= 1

    w.cu = driver
    checked = 0
    for idx in (0,1,3,4):
        for kib in trial.KIB:
            entry = next(r for r in trial.turns() if r[1]==idx and r[-1]==kib)
            trace.clear()
            before = trial.one(w,entry)
            calls = [v[0] for v in trace]
            trace.clear()
            row,marks = observe(trial,w,entry)
            need(w.cu is driver and w.np is np,'restore')
            need(calls==[v[0] for v in trace] and calls.count('guard')==2 and
                 calls.count('cuLaunchKernel')==calls.count('cuMemcpyDtoH_v2')==1,'dispatch')
            need(row['words']==before['words']==trial.WORDS and
                 row['boundaries'] and row['errors']==0,'comparison')
            post = [t for name,t in trace if name=='guard'][-1]
            start = [t for name,t in trace if name=='cuMemcpyDtoH_v2'][0]
            need(marks[0]<=start<=marks[1],'driver call outside marks')
            end = perf_counter_ns()-w.watch.t0
            v = validate(row,marks,post,end)
            need(v['checked_range_ns'][0]<=row['checked_ns']<=v['checked_range_ns'][1],
                 'completion range')
            reject(lambda:validate(dict(row,checked_ns=post+1),marks,post,end),'ordering')
            reject(lambda:validate(dict(row,checked_ns=marks[-1]+1),marks,post,end),'ordering')
            checked += trial.WORDS

    for bad,reason in [('copy','copy failure'),(0,'boundary'),(-1,'boundary'),
                       (device.PAD,'FP32 result'),(-1-device.PAD,'FP32 result')]:
        reject(lambda:observe(trial,w,entry),reason)
        need(w.cu is driver and w.np is np,'failure restore')
    print('Host substitute only. Instrumented words',checked,'five failures caught and restored.')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('reference',type=Path)
    a = ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    test(a.root.resolve(),a.reference.resolve())
