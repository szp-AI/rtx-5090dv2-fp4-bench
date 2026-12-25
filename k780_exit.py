"""End-of-kernel checks on the pinned synthetic K780 handoff. Windows x64.
No device access without --device. No power, clock, miner or driver changes.
Run from the repository alongside k780_tailstudy.py and its dependencies.
"""
import argparse, gzip, json, time, os, random
import k780_tailstudy as t
from k780_tailstudy import Path, ExitStack, C, check, digest, d, np, trace, verify_guards
from k780_handoff import h, schedule, N, NT

SEEDS = [921001+2*i for i in range(30)]
MARK = r'''extern "C" __global__ void probe(unsigned long long* dst){
    unsigned long long ns;
    asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(ns) :: "memory");
    *dst=ns;
}'''

def prepare(src,dll,folder):
    prefix,images = t.prepare(src,dll,folder)
    q,nt,sh = d.render(d.upstream(src),'upstream',None)
    q = trace(q,16)
    line = 'for (int j=0; j<16; j++) p.ids[(tile*16+j)*NT + threadIdx.x] = trace[j*NT + threadIdx.x];'
    check(q.count(line)==1 and q.count('tile*(S/64+1)')==1,'source anchor')
    q = q.replace('tile*(S/64+1)','tile*(S/64+2)').replace(line,line+'\n    record(S/64+1);')
    with os.add_dll_directory(str(dll.resolve().parent)):
        lib=C.CDLL(str(dll.resolve()))
        images['post']=t.build_one(lib,q,nt,sh,no_cache=True)
        meta={}
        cub,_=d.base.compile_only(lib,MARK,'-O3',record=meta)
    return prefix,images,(cub,meta)


def collect(dev,es,meter,prefix,images,marker):
    c=dev.call
    baseline=d.Loop(dev,es,*images['upstream'])
    variants=[d.Loop(dev,es,*images[k]) for k in ('watch16','post')]
    check(all(v.blocks==N and v.nt==NT for v in variants),'geometry')
    sentinel=dev.jit(es,marker[0])
    stamp=d.memory(dev,es,8)
    stamps=(d.ptr*1)(C.addressof(stamp))
    middle,stop=d.ptr(),d.ptr()
    for ev in (middle,stop):
        c('cuEventCreate',d.ref(ev),0)
        es.callback(c,'cuEventDestroy_v2',ev)
    def elapsed(u,v):
        ms=C.c_float()
        c('cuEventElapsedTime',d.ref(ms),u,v)
        check(0<=ms.value<550,'event duration')
        return round(ms.value*1e6)
    data=d.Data(dev,es,N,16384,81131,'greedy')
    verify=verify_guards(dev,es,data)
    data.clear()
    baseline.run(data)
    expected=verify().copy()
    sh=65536
    f=dev.jit(es,prefix[0])
    c('cuFuncSetAttribute',f,8,sh)
    active=d.i32()
    c('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(active),f,NT,C.c_size_t(sh))
    check(active.value==1 and dev.nsm==N,'CTA geometry')
    ctrl=np.empty((N,4),np.uint32)
    timestamps=np.empty((N,h.SAMPLES,2),np.uint64)
    guarded=np.empty(N*10*2+2048,np.uint64)
    tape=d.memory(dev,es,timestamps.nbytes)
    raw=d.memory(dev,es,guarded.nbytes)
    data.p.count=raw.value+8192
    maskdev=d.memory(dev,es,N*4)
    check(digest(expected)=='2dd9a70f30d07de48b998d6e26cff2f30f831cac01eb45dd5ae2fd90b098a683','output')
    result=dict(trace=digest(expected),rows=[],negative=[])
    def go(prime,duration,mask,bad,extra):
        watch=variants[extra]
        ntimes=9+extra
        data.clear()
        c('cuMemcpyHtoD_v2',maskdev,d.ptr(mask.ctypes.data),C.c_size_t(mask.nbytes))
        for p,b in [(dev.out,ctrl),(tape,timestamps),(raw,guarded)]:
            c('cuMemsetD8Async',p,0x97,C.c_size_t(b.nbytes),dev.stream)
        values=(h.MODES.index(prime),0,duration,h.A,h.B,0x22222222,0x3c003c00,0x44444444,0x38383838)
        args=[dev.out,tape,maskdev]+[d.u32(i) for i in values]+[C.c_float(0 if bad else 1),d.u32(bad)]
        argv=(d.ptr*len(args))(*(C.addressof(k) for k in args))
        c('cuMemsetD8Async',stamp,0,C.c_size_t(8),dev.stream)
        c('cuEventRecord',dev.start,dev.stream)
        c('cuLaunchKernel',f,N,1,1,NT,1,1,sh,dev.stream,argv,None)
        c('cuEventRecord',middle,dev.stream)
        c('cuLaunchKernel',watch.func,N,1,1,NT,1,1,watch.sh,dev.stream,data.argv,None)
        c('cuEventRecord',dev.end,dev.stream)
        c('cuLaunchKernel',sentinel,1,1,1,1,1,1,0,dev.stream,stamps,None)
        c('cuEventRecord',stop,dev.stream)
        c('cuEventSynchronize',stop)
        sentinel_ns=d.u64()
        c('cuMemcpyDtoH_v2',d.ref(sentinel_ns),stamp,C.c_size_t(8))
        times=[elapsed(u,v) for u,v in [(dev.start,middle),(middle,dev.end),(dev.end,stop),(dev.start,stop)]]
        check(abs(sum(times[:3])-times[3])<16,'split sum')
        for p,b in [(dev.out,ctrl),(tape,timestamps),(raw,guarded)]:
            c('cuMemcpyDtoH_v2',d.ptr(b.ctypes.data),p,C.c_size_t(b.nbytes))
        verify(expected)
        check((ctrl[:,0]==(0 if bad else NT)).all(),'arithmetic control')
        check((ctrl[:,1]>0).all() and (ctrl[:,1]<112).all(),'duration')
        check(np.all(timestamps[:,2:]==0x9797979797979797),'extra iteration')
        check(np.all(guarded[:1024]==0x9797979797979797) and
              np.all(guarded[1024+N*ntimes*2:]==0x9797979797979797),'marker sentinel')
        prior=timestamps[:,:2,:]
        probe=guarded[1024:1024+N*ntimes*2].reshape(N,ntimes,2)
        for record in (prior,probe):
            sm=record[:,:,1]>>32
            check((sm==sm[:,:1]).all() and set(sm[:,0])==set(range(N)),'SM movement')
        i=np.argsort(ctrl[:,3])
        j=np.argsort(probe[:,0,1]>>32)
        check((ctrl[i,2]==mask).all() and (ctrl[:,3]==prior[:,0,1]>>32).all(),'group')
        a=prior[i,:,0].astype(np.int64)
        b=probe[j,:,0].astype(np.int64)
        need_time=(a[:,1]-a[:,0]>=duration).all() and b.min()>=a.max() and np.diff(b,axis=1).min()>0
        check(need_time and np.all(a>0),'time order')
        ticks=np.diff((probe[j,:,1]&0xffffffff).astype(np.int64),axis=1)%2**32
        check(ticks.min()>0,'ticks')
        check(sentinel_ns.value>=int(b.max()),'sentinel order')
        t0=int(a.min())
        return dict(extra=extra,good=int(ctrl[:,0].sum()),events_ns=times,pre_end=int(a.max())-t0,
                    start=(b[:,0]-t0).tolist(),last=(b[:,8]-t0).tolist(),
                    post=(b[:,9]-t0).tolist() if extra else [],sentinel=sentinel_ns.value-t0)
    for name in h.MODES:
        for extra in (0,1):
            item=go(name,320000,np.arange(N,dtype=np.uint32)%2,True,extra)
            result['negative'].append(item['good'])
            meter.sample()
    deadline=time.perf_counter()+110
    for si,seed in enumerate(SEEDS):
        cases=[x for x in schedule(seed) if x[1]==1600000 and x[2] in ('int8','fp4')]
        check(len(cases)==40,'schedule')
        order=[0,1]*20
        random.Random(seed+99000).shuffle(order)
        for (rep,length,tag,inv,mask),first in zip(cases,order):
            for extra in (first,1-first):
                check(time.perf_counter()<deadline,'time budget')
                time.sleep(.004)
                x=go(tag,length,mask,False,extra)
                result['rows'].append(dict(seed=seed,rep=rep,prime=tag,inv=inv,**x,**meter.sample()))
        if si%5==4:print('paired batches',si+1,flush=True)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','nvrtc','inputs'):p.add_argument(k,type=Path)
    p.add_argument('--device',type=Path)
    args=p.parse_args()
    check(not args.device or not args.device.exists(),'new filename required')
    prefix,images,marker=prepare(args.source,args.nvrtc,args.inputs)
    out=dict(images={k:digest(v[0]) for k,v in images.items()},post=images['post'][1],
             prefix=digest(prefix[0]),marker=marker[1])
    print('post',out['images']['post'],[out['post'][k] for k in ('regs','stores','loads')],flush=True)
    if not args.device:return
    info=d.gpu()
    check(info['driver']=='595.79' and info['gpu']=='NVIDIA GeForce RTX 5090 D v2','device')
    with ExitStack() as es:
        meter=d.Meter(es)
        out.update(driver=info['driver'],gpu=info['gpu'],idle=d.wait_idle(meter,90))
        dev=d.Device(es)
        out.update(collect(dev,es,meter,prefix,images,marker))
        out['last_sample']=meter.sample()
    print('GPU DONE',flush=True)
    with args.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(out,allow_nan=False,separators=(',',':')).encode(),compresslevel=3,mtime=0))

if __name__=='__main__':main()
