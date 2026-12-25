"""Run a fresh, timed holdout of register cases including all host work inside each window."""
import ctypes as C
from contextlib import ExitStack
import os, tempfile, random, time
import numpy as np
import k780_issue as issue
import k780_reg25 as reg
from k780_issue import d, r, check, digest, guard, N

COUNT=32
TAGS=('0','8','12')
FP='fp4-8'
WORK={**{k:reg.OPS for k in TAGS},FP:N*issue.COUNT*32768}


def plan():
    rng=random.Random(259323)
    tags=list(TAGS)
    for i,seed in enumerate((57,71,89,101)):
        rng.shuffle(tags)
        for j,seq in enumerate((tags,tags[::-1])):
            for tag in seq:yield 2*i+j,tag,seed,1.5
    yield 8,FP,0,60


def build(lib,args,tmp):
    bins={}
    for tag in TAGS:
        rec={}
        cub,log=d.base.compile_only(lib,reg.generate(tag),'-O3',record=rec)
        bins[tag]=(cub,dict(compile_audit=rec,nt=256,smem=65536,regs=int(log.split(' registers')[0].split()[-1])))
    bins[FP]=r.build_one(lib,issue.arm('fp4','8'),32,65536,no_cache=True)
    import gzip,json
    for name,tags in (('reg25',TAGS),('issue',[FP])):
        with gzip.open(issue.Path(__file__).with_name(f'k780_{name}.json.gz')) as f:spec=json.load(f)
        for tag in tags:
            check(digest(bins[tag][0])==spec['images'][tag]['compile_audit']['cubin_sha256'],'image changed')
    return bins


def collect(args,bins):
    with ExitStack() as es:
        dev,meter,out=issue.enter(es,args)
        loops={k:d.Loop(dev,es,*v) for k,v in bins.items()}
        check(all(x.blocks==N for x in loops.values()),'occupancy')
        out.update(images={k:v[1] for k,v in bins.items()},runs=[])
        c=dev.call
        buf=np.empty((COUNT,N,4),'<u8')
        raw=d.memory(dev,es,buf.nbytes)
        def run(batch,tag,seed,seconds):
            guard()
            fp=tag==FP
            vals=[d.u32(x) for x in ((4096,0x22222222,0x22222222,0x44444444,0x38383838,1048576)
                  if fp else (reg.ITERS,seed,0))]
            host=buf if fp else buf.view('<u4').ravel()[:COUNT*N].reshape(COUNT,N)
            addrs=[d.u64(raw.value+i*host[0].nbytes) for i in range(COUNT)]
            vec=[(d.ptr*(len(vals)+1))(*(C.addressof(v) for v in [p]+vals)) for p in addrs]
            obj=dict(batch=batch,key=tag,seed=seed,seconds=seconds,blocks=[])
            start=time.perf_counter_ns()
            elapsed=0
            while elapsed<seconds*1e9:
                if len(obj['blocks'])%6==0:guard()
                c('cuMemsetD8Async',raw,0xa5,C.c_size_t(host.nbytes),dev.stream)
                c('cuEventRecord',dev.start,dev.stream)
                for argv in vec:c('cuLaunchKernel',loops[tag].func,N,1,1,256,1,1,65536,dev.stream,argv,None)
                c('cuEventRecord',dev.end,dev.stream)
                c('cuEventSynchronize',dev.end)
                m=C.c_float()
                c('cuEventElapsedTime',d.ref(m),dev.start,dev.end)
                check(0<m.value<550,'duration')
                met=meter.sample()
                c('cuMemcpyDtoH_v2',d.ptr(host.ctypes.data),raw,C.c_size_t(host.nbytes))
                good=host[:,:,1] if fp else host
                check(np.all(good==256),'wrong result')
                distinct=N
                if fp:
                    check(np.all(host[:,:,3]>host[:,:,2]),'timer')
                    distinct=int(1+np.min(np.count_nonzero(np.diff(np.sort(host[:,:,0],axis=1),axis=1),axis=1)))
                elapsed=time.perf_counter_ns()-start
                obj['blocks'].append([elapsed,round(m.value*1e6),int(good.sum()),distinct if fp else None,met])
                if fp and len(obj['blocks'])%150==0:print('FP4',elapsed/1e9,met,flush=True)
            obj['wall']=time.perf_counter_ns()-start
            obj['launches']=COUNT*len(obj['blocks'])
            print(batch,tag,seed,round(obj['wall']/1e9,3),round(WORK[tag]*obj['launches']/obj['wall']/1e3,2),flush=True)
            return obj
        for z in plan():out['runs'].append(run(*z))
        guard()
        r.write_new(args.device,out)


if __name__=='__main__':
    args=r.parse(__doc__)
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        bins=build(issue.tools(args),args,tmp)
    if args.device:collect(args,bins)
