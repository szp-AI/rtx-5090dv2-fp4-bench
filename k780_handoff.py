"""Run one balanced history kernel and then pinned instrumented K780 in the same stream.
CPU-only by default. The optional GPU run uses synthetic matrices and no job data.
"""
import k780_history as h
import k780_forward as v
from k780_scope import d, C, Path, np, check, os, ExitStack, gzip, json, digest, argparse, verify_guards, balanced
import random
import time

SEED=781729
ROUNDS=10
NT=256
N=170


def schedule(seed):
    rng=random.Random(seed)
    for rep in range(ROUNDS):
        cases=[(length,name) for length in h.DURATIONS for name in h.MODES]
        rng.shuffle(cases)
        for duration,prime in cases:
            flags=[0,1]*85
            rng.shuffle(flags)
            for inv in (0,1):
                yield rep,duration,prime,inv,np.asarray([v^inv for v in flags],dtype=np.uint32)


def build(src,dll):
    dll=dll.resolve(strict=True)
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ['PATH']
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        meta={}
        # Keep just the prefix and its two time stamps. Other code is the same.
        prefix=h.source().replace('112+16 && segment<=16','112+0 && segment<=0')
        check(prefix!=h.source(),'prefix loop')
        cub,_=d.base.compile_only(lib,prefix,'-O3',record=meta)
        check(digest(cub)==meta['cubin_sha256'],'prefix image')
        orig=d.upstream(src)
        images={tag:v.build_one(lib,*v.render(orig,tag)) for tag in ('upstream','PL30','readB_pl')}
    ref=json.load(gzip.open(Path(__file__).with_name('k780_forward.json.gz')))
    for tag,(data,m) in images.items():
        check(digest(data)==ref['profiles'][tag]['module_input_sha256'],'candidate drift '+tag)
    return (cub,meta),images


def handoff(dev,es,meter,root,prefix,baseline):
    c=dev.call
    ref=json.load(gzip.open(Path(__file__).with_name('k780_bridgeA.json.gz')))
    code=(root/'watch16.cubin').read_bytes()
    check(digest(code)==ref['profiles']['watch16']['module_input_sha256'],'instrumented image')
    watch=d.Loop(dev,es,code,ref['profiles']['watch16'])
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
    check(active.value==1 and watch.blocks==N,'CTA geometry')
    ctrl=np.empty((N,4),np.uint32)
    timestamps=np.empty((N,h.SAMPLES,2),np.uint64)
    guarded=np.empty(N*9*2+2048,np.uint64)
    tape=d.memory(dev,es,timestamps.nbytes)
    raw=d.memory(dev,es,guarded.nbytes)
    data.p.count=raw.value+8192
    maskdev=d.memory(dev,es,N*4)
    result=dict(meta=prefix[1],image=digest(code),trace=digest(expected),seed=SEED,rows=[])
    def go(prime,duration,mask,bad):
        data.clear()
        c('cuMemcpyHtoD_v2',maskdev,d.ptr(mask.ctypes.data),C.c_size_t(mask.nbytes))
        for p,b in [(dev.out,ctrl),(tape,timestamps),(raw,guarded)]:
            c('cuMemsetD8Async',p,0x97,C.c_size_t(b.nbytes),dev.stream)
        values=(h.MODES.index(prime),0,duration,h.A,h.B,0x22222222,0x3c003c00,0x44444444,0x38383838)
        args=[dev.out,tape,maskdev]+[d.u32(i) for i in values]+[C.c_float(0 if bad else 1),d.u32(bad)]
        argv=(d.ptr*len(args))(*(C.addressof(k) for k in args))
        c('cuEventRecord',dev.start,dev.stream)
        c('cuLaunchKernel',f,N,1,1,NT,1,1,sh,dev.stream,argv,None)
        c('cuLaunchKernel',watch.func,N,1,1,NT,1,1,watch.sh,dev.stream,data.argv,None)
        c('cuEventRecord',dev.end,dev.stream)
        c('cuEventSynchronize',dev.end)
        ms=C.c_float()
        c('cuEventElapsedTime',d.ref(ms),dev.start,dev.end)
        check(0<ms.value<550,'event')
        for p,b in [(dev.out,ctrl),(tape,timestamps),(raw,guarded)]:
            c('cuMemcpyDtoH_v2',d.ptr(b.ctypes.data),p,C.c_size_t(b.nbytes))
        verify(expected)
        check((ctrl[:,0]==(0 if bad else NT)).all(),'arithmetic control')
        check((ctrl[:,1]>0).all() and (ctrl[:,1]<112).all(),'duration')
        check(np.all(timestamps[:,2:]==0x9797979797979797),'extra iteration')
        check(np.all(guarded[:1024]==0x9797979797979797) and
              np.all(guarded[-1024:]==0x9797979797979797),'marker sentinel')
        prior=timestamps[:,:2,:]
        probe=guarded[1024:-1024].reshape(N,9,2)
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
        return dict(mask=mask.tolist(),warm=ctrl[i,1].tolist(),good=int(ctrl[:,0].sum()),ms=ms.value,
                    prefix=(a-a.min()).tolist(),start=(b[:,0]-a.min()).tolist(),
                    ns=np.diff(b,axis=1).tolist(),ticks=ticks.tolist())
    result['negative']=[]
    for name in h.MODES:
        item=go(name,320000,np.arange(N,dtype=np.uint32)%2,True)
        result['negative'].append(item['good'])
        meter.sample()
    for rep,length,tag,inv,mask in schedule(SEED):
        time.sleep(.004)
        x=go(tag,length,mask,False)
        result['rows'].append(dict(rep=rep,delay=length,prime=tag,inv=inv,**x,**meter.sample()))
    print('TRANSFER DONE',len(result['rows']),flush=True)
    return result


def sustained(dev,meter,loops):
    rng=random.Random(SEED)
    seeds=(274111,274123,274127,274139,274147,274163,274171,274177)
    results=[]
    for seed in seeds:
        with ExitStack() as es:
            data=d.Data(dev,es,1360,65536,seed,'greedy')
            verify=verify_guards(dev,es,data)
            data.clear()
            loops['upstream'].run(data)
            expected=verify().copy()
            record=dict(data_seed=seed,names=list(loops),reference=digest(expected),ops=data.ops,rows=[])
            for tag,loop in loops.items():
                data.clear()
                loop.run(data)
                verify(expected)
                meter.sample()
            for i,order in enumerate(balanced(rng,list(loops))):
                for tag in order:
                    data.clear()
                    ms=loops[tag].run(data,10)
                    verify(expected)
                    record['rows'].append(dict(name=tag,rep=i,n=10,ms=ms,**meter.sample()))
            results.append(record)
            print('holdout',seed,flush=True)
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('inputs',type=Path)
    p.add_argument('--device',type=Path)
    args=p.parse_args()
    prefix,images=build(args.source,args.nvrtc)
    print('Images checked',prefix[1]['cubin_sha256'],flush=True)
    if args.device is None:return
    check(not args.device.exists(),'new output required')
    info=d.gpu()
    with ExitStack() as es:
        dev=d.Device(es)
        check(dev.nsm==N,'device')
        meter=d.Meter(es)
        idle=d.wait_idle(meter,90)
        loops={k:d.Loop(dev,es,*v) for k,v in images.items()}
        out=handoff(dev,es,meter,args.inputs,prefix,loops['upstream'])
        out.update(idle=idle,gpu=info['gpu'],driver=info['driver'],profiles={k:v[1] for k,v in images.items()})
        out['tests']=sustained(dev,meter,loops)
        out['last']=meter.sample()
    with args.device.open('xb') as fp:
        fp.write(gzip.compress(json.dumps(out,separators=(',',':'),allow_nan=False).encode(),compresslevel=3,mtime=0))
    print('HANDOFF DONE',flush=True)


if __name__=='__main__':main()
