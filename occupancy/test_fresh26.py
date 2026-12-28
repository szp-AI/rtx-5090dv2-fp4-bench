"""CPU tests of the actual occupancy adapter and four-shot synchronous reads."""
import argparse
import ctypes as ct
from pathlib import Path
import sys
from time import perf_counter_ns
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from dispatch26 import load,need,pin
from prime26 import prime_known
import numpy as np


def run(root,ref):
    _,_,fixtures,_,dev=load(root,ref)
    src=root/'occupancy'
    pin(src/'residency.py','90739eff8ec55fe8bb2ee8350700e745a078eba8333d8f0bc7b6d099f930639c')
    pin(src/'return_witness.py','6d79c8d768589fb3072711b80eef7f95cfdc640b23fac500562118ef6f731d94')
    sys.path.insert(0,str(src))
    import residency as trial
    import return_witness as rw
    plan=trial.checks(root)
    w=object.__new__(dev.Work)
    w.np=np
    w.host=np.zeros(dev.STRIDE,'u1')
    w.out=dev.U(1)
    w.fs={trial.NAME:object()}
    w.arms=plan['arms']
    w.stream,w.start,w.stop=object(),object(),object()
    w.gold=[y.view('<u4').ravel() for _,y,_ in fixtures]
    w.ins=[[[dev.U(x.ctypes.data),dev.U(y.ctypes.data),
             dev.U(1+dev.PAD+j*dev.STRIDE),dev.J(n)] for j in range(4)]
           for (x,y),_,n in fixtures]
    def now():
        return perf_counter_ns()-w.watch.t0
    guards=[]
    w.watch=SimpleNamespace(t0=perf_counter_ns(),guard=lambda:guards.append(now()))

    def invoke(entry,policy,skip=None,count=1):
        index=entry[1]
        gold=w.gold[index].view('u1')
        guards.clear()
        launches=[]
        reads=[]
        def driver(name,*args):
            if name=='cuLaunchKernel':
                j=len(launches)
                need(args[0] is w.fs[trial.NAME] and
                     args[1:8]==(1020,1,1,256,1,1,entry[-1]*1024) and
                     args[8] is w.stream and args[10] is None,'launch shape')
                need([ct.cast(x,ct.POINTER(k))[0] for x,k in
                      zip(args[9],(dev.U,dev.U,dev.U,dev.J),strict=True)]==
                     [z.value for z in w.ins[index][j]],'parameter positions')
                launches.append(j)
            elif name=='cuEventElapsedTime':
                ct.cast(args[0],ct.POINTER(dev.F))[0]=30.0*count
            elif name=='cuMemcpyDtoH_v2':
                j=len(reads)
                need(len(guards)==2 and len(launches)==count and j<count and
                     [a.value for a in args]==[w.host.ctypes.data,1+j*dev.STRIDE,dev.STRIDE],
                     'copy contract')
                before=now()
                if policy=='each' or (policy=='first' and j==0):
                    prime_known(w.host,gold)
                start=now()
                if skip!=j:
                    w.host[:dev.PAD].fill(0x96)
                    w.host[-dev.PAD:].fill(0x96)
                    w.host[dev.PAD:-dev.PAD]=gold
                reads.append([before,start,now()])
            else:
                need(name in ('cuMemsetD8Async','cuStreamSynchronize','cuEventRecord'),'call')
        w.cu=driver
        try:
            if count==1:
                row,marks=rw.observe(trial,w,entry)
                need(marks[0]<=reads[0][0]<=reads[0][1]<=reads[0][2]<=marks[1],
                     'fill and copy not inside callback')
                rw.validate(row,marks,guards[-1],now())
            else:
                need(entry[-1]==0 and count==4,'R61 uses zero dynamic bytes')
                row=w.run('screen',index,0,trial.NAME,4)
            need(row['words']==trial.WORDS*count and len(reads)==count and
                 row['end_ns']<=guards[1]<=reads[0][0]<=reads[-1][2]<=row['checked_ns'],
                 'timing inclusion')
        except ValueError as ex:
            need(str(ex)=='boundary' and skip is not None and len(reads)==skip+1,
                 'wrong rejection or failure to stop')
            return False
        finally:
            need(w.cu is driver and w.np is np,'observation state')
        return True

    verified=0
    repeats=[]
    steps,_=trial.trial_plan(trial.BALANCED)
    for i in (0,1,3,4):
        for n in trial.KIB:
            pairs=[(a,b) for a,b in zip(steps,steps[1:]) if a[1]==b[1]==i and b[-1]==n]
            if pairs:
                first,second=pairs[0]
            else:
                # Initial layout and warm entries have no same-input predecessor.
                # Repeat them as extra tests only, never add to the schedule counts.
                first=second=next(r for r in steps if r[1]==i and r[-1]==n)
                repeats.append((i,n))
            for mode in ('legacy','each'):
                need(invoke(first,mode) and invoke(second,mode),'clean transfer')
                need(invoke(first,mode) and invoke(second,mode,0)==(mode=='legacy'),
                     'same input omission')
            verified+=1
    need(repeats==[(0,0),(1,29)],'extra tests')
    batch=next(e for e in steps if e[1]==3 and e[-1]==0)
    for mode in ('legacy','first','each'):
        need(invoke(batch,mode,count=4),'clean four-shot batch')
        for missing in (1,2,3):
            need(invoke(batch,mode,missing,4)==(mode!='each'),'per-copy preparation')
    for host,source in [(w.host,w.host[dev.PAD:-dev.PAD]),(w.host,w.gold[3].view('u1')[:-1]),
                        (w.host[:-1],w.gold[3].view('u1'))]:
        try:
            prime_known(host,source)
        except ValueError:
            continue
        raise AssertionError('alias or truncation')
    print('CPU only.',verified,'c8x64 input/reservation combinations, three batch policies, '
          'alias and truncation checks passed.')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('ref',type=Path)
    a=cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    run(a.root.resolve(),a.ref.resolve())
