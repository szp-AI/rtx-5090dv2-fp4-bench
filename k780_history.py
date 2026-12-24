"""SM-local randomized history experiment. No miner, clocks, PM permissions or network.
Builds one SM120a program with four Matrix modes and one scalar arithmetic control.
"""
from k780_bridge import d, C, Path, os, argparse, check, digest, gzip, json, random, np, ExitStack
from k780_concurrent import A, B, matrix
import itertools
import time

MODES = ('scalar', 'int8', 'fp4', 'h16', 'h32')
STEPS = 16
SAMPLES = STEPS + 2
NSM = 170
THREADS = 256
SEED = 240195
DURATIONS = (320000, 1600000)


def source():
    branches = []
    for i, name in enumerate(MODES):
        branches.append('case '+str(i)+': {\n'+matrix(name)+'\nbreak; }')
    return r'''
extern "C" __global__ void probe(unsigned *out, unsigned long long *times,
        const unsigned *mask, unsigned treatment, unsigned test, unsigned duration,
        unsigned ai, unsigned bi, unsigned fp, unsigned hf, unsigned meta,
        unsigned scale, float main_x, unsigned bad) {
    const int t=threadIdx.x;
    unsigned sm;
    asm volatile("mov.u32 %0, %%smid;" : "=r"(sm));
    // Exactly 170 SMs are required, checked on the host. No indexing beyond mask.
    unsigned chosen = sm<170 ? mask[sm] : 0;
    unsigned long long *dst = times + blockIdx.x*STRIDE;
    bool good=true;
    auto now = [&]() {
        unsigned long long ns;
        asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(ns) :: "memory");
        return ns;
    };
    auto stamp = [&](int idx) {
        __syncthreads();
        if (t==0) {
            unsigned sid,cyc;
            unsigned long long ns=now();
            asm volatile("mov.u32 %0, %%clock;" : "=r"(cyc));
            asm volatile("mov.u32 %0, %%smid;" : "=r"(sid));
            dst[2*idx]=ns;
            dst[2*idx+1]=((unsigned long long)sid<<32)|cyc;
        }
        __syncthreads();
    };
    stamp(0);
    const unsigned long long limit=now()+duration;
    int warm=0, segment=0;
    // No inter-block polling. All threads in a CTA agree on every loop decision.
    #pragma unroll 1
    for(int i=0;i<112+SEGMENTS && segment<=SEGMENTS;i++){
        unsigned op = segment==0 ? (chosen ? treatment : 0) : test;
        unsigned a = bad ? 0 : (op==1 ? ai : op==2 ? fp : hf);
        unsigned b = op==1 ? bi : op==2 ? fp : hf;
        switch(op){
            BRANCHES
        }
        if(segment==0){
            ++warm;
            int done=__syncthreads_or(t==0 && (now()>=limit || warm==112));
            if(!done)continue;
        }
        stamp(++segment);
    }
    unsigned n=__syncthreads_count(good);
    if(t==0){
        out[4*blockIdx.x]=n;
        out[4*blockIdx.x+1]=warm;
        out[4*blockIdx.x+2]=chosen;
        out[4*blockIdx.x+3]=sm;
    }
}
'''.replace('STRIDE',str(SAMPLES*2)).replace('SEGMENTS',str(STEPS)).replace('BRANCHES','\n'.join(branches))


def build(dll):
    dll=dll.resolve(strict=True)
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ['PATH']
    meta={}
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        cub,log=d.base.compile_only(lib,source(),'-O3',record=meta)
    check(digest(cub)==meta['cubin_sha256'],'image')
    print(digest(cub),log[-360:],flush=True)
    return cub,meta


def schedule(seed, rounds, extra=False):
    rng=random.Random(seed)
    for rep in range(rounds):
        tests=('int8','fp4','h32')+(('scalar',) if extra else ())
        cases=list(itertools.product(DURATIONS, tests, MODES))
        rng.shuffle(cases)
        for duration,test,prime in cases:
            flags=[0,1]*(NSM//2)
            rng.shuffle(flags)
            for inv in (0,1):
                mask=np.asarray([v^inv for v in flags],dtype=np.uint32)
                yield rep,duration,test,prime,inv,mask


def run(cub,meta,seed,rounds,extra=False):
    info=d.gpu()
    out=dict(gpu=info['gpu'],driver=info['driver'],meta=meta,seed=seed,rounds=rounds,rows=[])
    with ExitStack() as es:
        dev=d.Device(es)
        meter=d.Meter(es)
        check(dev.nsm==NSM,'geometry')
        out['idle']=d.wait_idle(meter,90)
        c=dev.call
        f=dev.jit(es,cub)
        smem=65536
        c('cuFuncSetAttribute',f,8,smem)
        occ=d.i32()
        c('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(occ),f,THREADS,C.c_size_t(smem))
        check(occ.value==1,'one resident CTA per SM')
        host=np.empty((NSM,SAMPLES,2),np.uint64)
        ctrl=np.empty((NSM,4),np.uint32)
        tape=d.memory(dev,es,host.nbytes)
        maskdev=d.memory(dev,es,4*NSM)
        def launch(duration,test,prime,mask,bad=False):
            c('cuMemcpyHtoD_v2',maskdev,d.ptr(mask.ctypes.data),C.c_size_t(mask.nbytes))
            values=(MODES.index(prime),MODES.index(test),duration,A,B,0x22222222,0x3c003c00,0x44444444,0x38383838)
            args=[dev.out,tape,maskdev]+[d.u32(i) for i in values]+[C.c_float(0 if bad else 1),d.u32(bad)]
            argv=(d.ptr*len(args))(*(C.addressof(k) for k in args))
            for p,h in ((dev.out,ctrl),(tape,host)):
                c('cuMemsetD8Async',p,0,C.c_size_t(h.nbytes),dev.stream)
            ms=d.interval(dev,f,NSM,THREADS,smem,argv,1)
            for p,h in ((dev.out,ctrl),(tape,host)):
                c('cuMemcpyDtoH_v2',d.ptr(h.ctypes.data),p,C.c_size_t(h.nbytes))
            check((ctrl[:,0]==(0 if bad else THREADS)).all(),'arithmetic result')
            ids=host[:,:,1]>>32
            ns=host[:,:,0].astype(np.int64)
            tick=(host[:,:,1]&0xffffffff).astype(np.int64)
            check(np.all(ids==ctrl[:,3,None]),'SM movement')
            order=np.argsort(ctrl[:,3])
            check((ctrl[order,3]==np.arange(NSM)).all(),'SM coverage')
            check((ctrl[order,2]==mask).all(),'SM allocation')
            check((ctrl[:,1]>0).all() and (ctrl[:,1]<112).all(),'prefix watchdog')
            dt=np.diff(ns,axis=1)
            ticks=np.diff(tick,axis=1)%2**32
            check(ns.min()>0 and dt.min()>0 and ticks.min()>0 and min(dt[:,0])>=duration,'timestamps')
            return dict(event_ms=ms, good=int(ctrl[:,0].sum()),mask=mask.tolist(),warm=ctrl[order,1].tolist(),
                        start=(ns[order,0]-ns.min()).tolist(),ns=dt[order].tolist(),ticks=ticks[order].tolist())
        first=np.arange(NSM,dtype=np.uint32)%2
        out['negative']=[]
        for name in MODES:
            out['negative'].append(launch(320000,name,name,first,True)['good'])
            launch(320000,name,name,first)
            meter.sample()
        print('HISTORY VERIFIED',flush=True)
        if extra:out['extra']=True
        for rep,duration,test,prime,inv,mask in schedule(seed,rounds,extra):
            time.sleep(.004)
            result=launch(duration,test,prime,mask)
            out['rows'].append(dict(rep=rep,delay=duration,test=test,prime=prime,inv=inv,
                                    **meter.sample(),**result))
            if len(out['rows'])%60==0:print('history',len(out['rows']),flush=True)
        out['final']=meter.sample()
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('--device',type=Path)
    p.add_argument('--seed',type=int,default=SEED)
    p.add_argument('--rounds',type=int,default=6,choices=range(1,11))
    p.add_argument('--extra',action='store_true',help='also test scalar probes')
    a=p.parse_args()
    cub,meta=build(a.nvrtc)
    if a.device is None:return
    check(not a.device.exists(),'new output required')
    data=run(cub,meta,a.seed,a.rounds,a.extra)
    with a.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(data,allow_nan=False,separators=(',',':')).encode(),compresslevel=3,mtime=0))
    print('HISTORY DONE',flush=True)


if __name__=='__main__':main()
