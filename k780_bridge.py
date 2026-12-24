"""Interleave K780, synthetic Tensor Core and FFMA checks in one CUDA context.
Only the explicit --device mode runs kernels. Never sets clocks or power.
"""
from k780_scope import (d, C, Path, os, argparse, check, digest, gzip, json, random, np,
                        attach, build_one, trace, verify_guards, ExitStack)
from k780_concurrent import matrix, A, B, P, NI
import time


def generate(tag):
    return r'''
extern "C" __global__ void probe(unsigned *out, unsigned long long *times,
        unsigned a, unsigned b, unsigned meta, unsigned scale, float main_x) {
    bool good = true;
    auto stamp = [&](int part) {
        __syncthreads();
        if (threadIdx.x == 0) {
            unsigned long long ns;
            unsigned clock, sm;
            asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(ns) :: "memory");
            asm volatile("mov.u32 %0, %%clock;" : "=r"(clock));
            asm volatile("mov.u32 %0, %%smid;" : "=r"(sm));
            unsigned long long *dst = times + 2 * (blockIdx.x * (PARTS+1) + part);
            dst[0] = ns;
            dst[1] = ((unsigned long long)sm << 32) | clock;
        }
        __syncthreads();
    };
    stamp(0);
    #pragma unroll 1
    for (int part=0; part<PARTS; part++) {
        MAT
        stamp(part+1);
    }
    unsigned n=__syncthreads_count(good);
    if (threadIdx.x == 0) atomicAdd(out,n);
}
'''.replace('PARTS',str(P)).replace('MAT',matrix(tag))


def prepare(source,dll):
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ['PATH']
    code,nt,sh=d.render(d.upstream(source),'upstream',None)
    old=json.load(gzip.open(Path(__file__).with_name('k780_warm.json.gz')))
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        obj={'upstream':build_one(lib,code,nt,sh),'watch16':build_one(lib,trace(code,16),nt,sh)}
        for key,(cub,m) in obj.items():
            check(digest(cub)==old['profiles'][key]['module_input_sha256'],'K780 binary changed')
        for tag in ('int8','fp4','h16','h32','scalar'):
            m={}
            cub,_=d.base.compile_only(lib,generate(tag),'-O3',record=m)
            check(m['cubin_sha256']==digest(cub),'probe hash')
            obj[tag]=cub,m
    return obj,old['watch']['trace']


def test(obj,expected_hash,seed):
    with ExitStack() as es:
        info=d.gpu()
        dev=d.Device(es)
        check(dev.nsm==170,'device')
        meter=d.Meter(es)
        c=dev.call
        idle=d.wait_idle(meter,24)
        data=d.Data(dev,es,1360,65536,81131,'greedy')
        verify=verify_guards(dev,es,data)
        reset,read=attach(dev,es,data)
        loops={k:d.Loop(dev,es,*obj[k]) for k in ('upstream','watch16')}
        data.clear()
        loops['upstream'].run(data)
        expected=verify().copy()
        check(digest(expected)==expected_hash,'K780 mismatch')
        host=np.empty((170,P+1,2),np.uint64)
        mem=d.memory(dev,es,host.nbytes)
        sh=65536
        funcs={}
        for key,(cub,m) in obj.items():
            if key in loops:continue
            m['module_input_sha256']=digest(cub)
            f=dev.jit(es,cub)
            funcs[key]=f
            c('cuFuncSetAttribute',f,8,sh)
            for nt in (32,64,96,128,256):
                active=d.i32()
                c('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(active),f,nt,C.c_size_t(sh))
                check(active.value==1,'occupancy')

        def run(tag,warps,wrong=False):
            if tag in loops:
                reset()
                data.clear()
                ms=loops[tag].run(data)
                verify(expected)
                detail=read(16) if tag=='watch16' else {}
                return dict(event_ms=ms,**detail)
            nt=warps*32
            a,b=(A,B) if tag=='int8' else (0x22222222,)*2 if tag=='fp4' else (0x3c003c00,)*2
            args=[dev.out,mem,d.u32(0 if wrong else a),d.u32(b),d.u32(0x44444444),
                  d.u32(0x38383838),C.c_float(0 if wrong else 1)]
            argv=(d.ptr*len(args))(*(C.addressof(k) for k in args))
            c('cuMemsetD8Async',dev.out,0,C.c_size_t(4),dev.stream)
            c('cuMemsetD8Async',mem,0,C.c_size_t(host.nbytes),dev.stream)
            ms=d.interval(dev,funcs[tag],170,nt,sh,argv,1)
            n=d.u32()
            c('cuMemcpyDtoH_v2',d.ref(n),dev.out,C.c_size_t(4))
            check(n.value==(0 if wrong else 170*nt),'lane result')
            if wrong:return n.value
            c('cuMemcpyDtoH_v2',d.ptr(host.ctypes.data),mem,C.c_size_t(host.nbytes))
            sid=host[:,:,1]>>32
            ns=host[:,:,0].astype(np.int64)
            ticks=np.diff((host[:,:,1]&0xffffffff).astype(np.int64),axis=1)%2**32
            check(len(set(sid[:,0]))==170 and np.all(sid==sid[:,:1]),'SM mapping')
            check(ns.min()>0 and np.all(np.diff(ns,axis=1)>0) and np.all(ticks>0),'time')
            return dict(event_ms=ms,good=n.value,start=(ns[:,0]-ns.min()).tolist(),
                        ns=np.diff(ns,axis=1).tolist(),ticks=ticks.tolist(),sm=sid[:,0].tolist(),moves=0)

        out=dict(gpu=info['gpu'],driver=info['driver'],pre=idle,seed=seed,trace=expected_hash,
                 k780_ops=data.ops,P=P,NI=NI,negative={},rows=[],conditioning=[])
        cases=[(m,w) for m in ('int8','fp4') for w in (1,2,3,4,8)]
        cases+=[(m,8) for m in ('h16','h32','scalar','upstream','watch16')]
        for tag,w in cases:
            if tag not in loops:out['negative'][tag+'_'+str(w)]=run(tag,w,True)
            run(tag,w)
            meter.sample()
        t=time.perf_counter()
        while time.perf_counter()-t<1.5:
            loops['upstream'].run(data,4)
            out['conditioning'].append(meter.sample())
        verify(expected)
        rng=random.Random(seed)
        for rep in range(4):
            rng.shuffle(cases)
            for tag,w in cases:
                item=run(tag,w)
                out['rows'].append(dict(tag=tag,warps=w,rep=rep,**item,**meter.sample()))
            print('pass',rep,flush=True)
        out['final']=meter.sample()
        return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--seed',type=int,default=93791)
    p.add_argument('--device',action='store_true')
    a=p.parse_args()
    check(not a.output.exists() and a.output.name.endswith('.json.gz'),'fresh output name')
    dll=a.nvrtc.resolve(strict=True)
    obj,basis=prepare(a.source,dll)
    out=dict(profiles={k:m for k,(_,m) in obj.items()},nvrtc=digest(dll.read_bytes()))
    print('images',list(obj),flush=True)
    if a.device:out.update(test(obj,basis,a.seed))
    data=gzip.compress(json.dumps(out,separators=(',',':')).encode(),compresslevel=3,mtime=0)
    with a.output.open('xb') as f:f.write(data)


if __name__=='__main__':main()
