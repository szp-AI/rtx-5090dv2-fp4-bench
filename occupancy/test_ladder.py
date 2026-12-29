"""R61 Work.run with a Python-only driver substitute. Never loads CUDA."""
from pathlib import Path
from types import SimpleNamespace
import ctypes as ct
import sys
import json
import subprocess

sys.path.insert(0,str(Path(__file__).resolve().parent))
import ladder as t
from ladder import need
import residency


def fake_queries(fn, budget=102400):
    seen=[]
    def mock(api, result, handle, threads, count):
        need(api=='cuOccupancyMaxActiveBlocksPerMultiprocessor' and handle is fn and
             threads==256 and type(count) is ct.c_size_t,'query ABI')
        size=count.value
        limit=min(6,budget//(size+1024))
        ct.cast(result,ct.POINTER(ct.c_int))[0]=limit
        seen.append((size,limit))
    for size in (0,14336,17408,22016,29696,45056):
        out=ct.c_int()
        mock('cuOccupancyMaxActiveBlocksPerMultiprocessor',ct.byref(out),fn,256,ct.c_size_t(size))
        need(out.value==seen[-1][1],'output')
    return seen


def replay(root):
    import numpy as np
    t.check_host(root)
    arm=residency.checks(root)['arms']['c8x64']
    import device as d
    need(Path(d.__file__).resolve()==root/'r61/device.py','driver wrapper')
    fn=object()
    queries=fake_queries(fn)
    w=object.__new__(d.Work)
    w.fs={'c8x64':fn}
    w.arms={'c8x64':arm}
    w.np=np
    w.watch=SimpleNamespace(t0=d.clock(),guard=lambda:None)
    w.stream,w.start,w.stop=object(),object(),object()
    w.out,w.host=d.U(0),np.empty(d.STRIDE,'u1')
    w.ins=[[[d.U(0),d.U(0),d.U(0),d.J(1 if i==0 else 32768)]] for i in range(5)]
    # Sentinel words only; no FP4 arithmetic or device results.
    w.gold=[np.full(residency.WORDS,i,dtype='<u4') for i in range(5)]
    calls=[]
    def mock(name,*args):
        if name=='cuLaunchKernel':
            need(len(args)==11 and args[0] is fn and args[1:7]==(1020,1,1,256,1,1)
                 and args[8] is w.stream and args[10] is None,'dispatch ABI')
            rounds=ct.cast(args[9][3],ct.POINTER(d.J))[0]
            need(rounds==(1 if phase=='layout' else 32768),'rounds')
            calls.append([phase,index,side,args[7]])
        elif name=='cuEventElapsedTime':
            ct.cast(args[0],ct.POINTER(d.F))[0]=1.25
        elif name=='cuMemcpyDtoH_v2':
            need(args[2].value==d.STRIDE,'read size')
            w.host.fill(0x96)
            w.host[d.PAD:-d.PAD].view('<u4')[:]=w.gold[index]
        else:
            need(name in ('cuMemsetD8Async','cuStreamSynchronize','cuEventRecord'),'unexpected API')

    for phase,index,side,n in t.build()['schedule']:
        def dispatch(name,*args):
            if name=='cuLaunchKernel':
                need(args[7]==0 and type(n) is int,'original bytes')
                args=(*args[:7],n,*args[8:])
            return mock(name,*args)
        w.cu=dispatch
        # Poison the destination to avoid reusing a successful prior host copy.
        w.host.fill(255)
        row=w.run(phase,index,side,'c8x64',1)
        need(row['errors']==0 and row['boundaries'] and row['words']==4177920,'host controls')
    return queries,calls


def faults(queries,calls):
    rejected=0
    def refuse(q,r):
        nonlocal rejected
        try:
            t.validate_bytes(q,r)
        except ValueError:
            rejected+=1
            return
        raise AssertionError('mutation accepted')
    refuse(fake_queries(object(),131072),calls)
    for i,(n,b) in enumerate(queries):
        refuse(queries[:i]+[(n,b+1)]+queries[i+1:],calls)
    for n in (21504,22528):
        need(t.model(n)==t.model(22016)==4,'unchanged block count')
        refuse([(n if x==22016 else x,b) for x,b in queries],calls)
        refuse(queries,[[p,i,s,n if x==22016 else x] for p,i,s,x in calls])
    refuse(queries,calls[:-1])
    for row in calls:
        saved=row[3]
        row[3]=saved+1
        refuse(queries,calls)
        row[3]=saved
    need(rejected==990,'rejection count')
    return rejected


if __name__=='__main__':
    need(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,
         'python -I -B test_ladder.py ROOT')
    q,calls=replay(Path(sys.argv[1]).resolve())
    packet=dict(t.build(),mock=dict(queries=q,calls=calls))
    subprocess.run(['node','--permission','--allow-fs-read=.','ladder.cjs'],cwd=t.HERE,
                   input=json.dumps(packet).encode(),check=True,timeout=30)
    print('Synthetic only',t.validate_bytes(q,calls),'rejections',faults(q,calls))
