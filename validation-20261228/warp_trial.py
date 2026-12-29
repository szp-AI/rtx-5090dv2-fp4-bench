"""Bounded, isolated, opt-in test of warp timing envelopes. No clock controls."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as now
import argparse,sys,ctypes as c
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import *
import warp_build as build,warp_summary as audit,client_watch,pdh_pair
from precheck import wait_idle
P,U,F=c.c_void_p,c.c_size_t,c.c_float
MAX=8160*48+2*PAD
def relative(t):
    # Per-kernel epochs only. Drop absolute global and per-SM tick origins.
    import numpy as np
    a=t.reshape(-1,6)
    need((a[:,0]<65536).all() and (a[:,3]<65536).all(),'missing SM records')
    n=len(a)
    result=np.empty(n,dtype=[('a','<u4'),('b','<u4'),('start','<u8'),('end','<u8'),('ticks','<u8')])
    result['a']=a[:,0];result['b']=a[:,3]
    stamp=a[:,1].min()
    result['start']=a[:,1]-stamp;result['end']=a[:,4]-stamp
    result['ticks']=a[:,5]-a[:,2]
    raw=result.tobytes()
    need(len(raw)==n*audit.REC.size,'record size')
    return raw
def single(work,storage,phase,index,tag,trace):
    import numpy as np
    p=work;w=p.watch;cu=p.cu;stream=p.stream;g=p.arms[tag];observed=tag.endswith('_m')
    ts=lambda:now()-w.t0
    a=ts();w.guard();args=p.ins[index][0].copy()
    cu('cuMemsetD8Async',p.out,0x96,U(B+2*PAD),stream)
    if observed:
        need(g['warps']*48+2*PAD<=MAX,'warp volume')
        args.append(U(storage.value+PAD))
        cu('cuMemsetD8Async',storage,0x96,U(MAX),stream)
    argv=(P*len(args))(*(c.addressof(x) for x in args))
    cu('cuStreamSynchronize',stream)
    b=ts()
    cu('cuEventRecord',p.start,stream)
    cu('cuLaunchKernel',p.fs[tag],g['grid'],1,1,g['nt'],1,1,0,stream,argv,None)
    cu('cuEventRecord',p.stop,stream)
    cu('cuStreamSynchronize',stream)
    e=ts()
    elapsed=F();cu('cuEventElapsedTime',c.byref(elapsed),p.start,p.stop)
    event=round(elapsed.value*1e6)
    need(0<event<NS and e-b<1_200_000_000,'timing range')
    w.guard()
    v=p.host
    cu('cuMemcpyDtoH_v2',P(v.ctypes.data),p.out,U(B+2*PAD))
    need((v[:PAD]==0x96).all() and (v[-PAD:]==0x96).all() and
         np.array_equal(v[PAD:-PAD].view('<u4'),p.gold[index]),'measured output or boundaries')
    digest=None
    if observed:
        buf=np.empty(MAX,'u1');hi=PAD+g['warps']*48
        cu('cuMemcpyDtoH_v2',P(buf.ctypes.data),storage,U(MAX))
        need((buf[:PAD]==0x96).all() and (buf[hi:]==0x96).all(),'time slot boundaries')
        h=relative(buf[PAD:hi].view('<u8'))
        digest=sha(h);trace.extend(h)
    need(0<ts()<65*NS,'finite diagnostic')
    return dict(tag=tag,phase=phase,index=index,event=event,errors=0,boundaries=True,words=WORDS,
                digest=digest,start=a,begin=b,end=e,checked=ts())
def measure(arms,bins,data,inputs,args):
    import observer,device
    q,eng=observer.dependencies()
    where=args.device.resolve();where.mkdir()
    d=dict(complete=False,rows=[],inputs=sha(encode(inputs)),codes=sha(encode(arms)))
    trace=bytearray()
    try:
        wait_idle(q,args.wait)
        with ExitStack() as monitor:
            w=pdh_pair.monitor(observer,monitor,d,q,eng)
            w.ready()
            try:
                with ExitStack() as es:
                    v=device.Work(es,w,d,arms,bins,data)
                    d['capacity']=d.pop('device_capacity')
                    storage=U()
                    v.cu('cuMemAlloc_v2',c.byref(storage),U(MAX))
                    es.callback(v.cu,'cuMemFree_v2',storage)
                    for phase,idx,key in audit.layout():d['rows'].append(single(v,storage,phase,idx,key,trace))
                    w.guard(True);d['final_check']=True
            finally:
                w.guard(True);d['after_release']=True;d['end_ns']=now()-w.t0
        client_watch.audit(d);pdh_pair.audit(d)
        d.update(complete=True,trace=sha(trace))
        out=audit.verify(d,trace)
    except BaseException as e:
        d.update(complete=False,exception_type=type(e).__name__)
        raise
    finally:
        with (where/'warps.bin.gz').open('xb') as f:f.write(gzip.compress(trace,compresslevel=3,mtime=0))
        save(where/'markers.json.gz',d)
    save(where/'marker-results.json',out,False)
    print('Traced launches',len(d['rows']),'verified',out['words'],flush=True)
def main():
    a=argparse.ArgumentParser(description=__doc__)
    for n in ['release','compiler','reference']:a.add_argument(n,type=Path)
    m=a.add_mutually_exclusive_group(required=True)
    m.add_argument('--host',action='store_true');m.add_argument('--device',type=Path)
    a.add_argument('--wait',type=int,default=120)
    args=a.parse_args()
    arms,bins=build.compile_warps(args.release.resolve(),args.compiler.resolve())
    need(arms==read(root/'warp_compile.json'),'compilation')
    import preflight
    expected=read(root/'fp4_inputs.json')['screen']
    plan,data=preflight.offline(args.reference.resolve(),expected['seeds'])
    need(plan['inputs']==expected,'input replay')
    print('Host verification complete, 8 binaries with zero spills',flush=True)
    if args.device:measure(arms,bins,data,expected,args)
if __name__=='__main__':main()
