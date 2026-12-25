"""Compare equal work on fixed warps, CTA rendezvous and a warp work queue.
Default is compile only. A pre-existing 400 W limit and idle GPU are required.
Only generated constant, exactly checkable data. No jobs or device changes.
"""
from pathlib import Path
from contextlib import ExitStack
from itertools import permutations
import ctypes as C, os, json, gzip, time, argparse, random
import numpy as np
from k780_tailstudy import d, check, digest, A, B
from k780_concurrent import matrix

TAGS=('int8','fp4')
SM,NT,PARTS,BATCH=170,256,128,12
W=SM*(NT//32)
ALL=W*PARTS
MODES={'static':(0,4),'block':(1,4),'q1':(2,1),'q4':(2,4),'q16':(2,16)}
SEEDS=list(range(830101,830121,2))

def source(tag):
    return r'''
extern "C" __global__ void probe(unsigned *out,unsigned mode,unsigned chunk,
                    unsigned a,unsigned b,unsigned meta,unsigned scale) {
    const unsigned lane=threadIdx.x%32, warp=(blockIdx.x*blockDim.x+threadIdx.x)/32;
    unsigned done=0,sum=0,task=warp*chunk;
    bool good=true;
    // The first stripe is fixed, so each warp must execute nonzero work.
    // All remaining stripes have a unique atomic ticket in queue mode.
    #pragma unroll 1
    while (task<TOTAL) {
        #pragma unroll 1
        for(unsigned z=0;z<chunk;z++) {
            COMPUTE
        }
        done+=chunk;
        sum+=chunk*task+chunk*(chunk-1)/2;
        if (mode==1) __syncthreads();
        if (mode==2) {
            unsigned next=0;
            if (lane==0) next=atomicAdd(out,chunk);
            task=NW*chunk+__shfl_sync(0xffffffffu,next,0);
        } else task+=NW*chunk;
    }
    unsigned mask=__ballot_sync(0xffffffffu,good);
    if(lane==0) {
        out[1+warp*3]=done;
        out[2+warp*3]=sum;
        out[3+warp*3]=mask;
    }
}
'''.replace('TOTAL',str(ALL)+'u').replace('NW',str(W)+'u').replace('COMPUTE',matrix(tag))

def prepare(dll):
    dll=dll.resolve(strict=True)
    check(digest(dll.read_bytes())=='d9adefe6df8a585ddbfabeab4a3a374d7601faf32d31316df933be71bcb14240','NVRTC')
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ['PATH']
    images={}
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        for tag in TAGS:
            code=source(tag)
            check(code.count('mma.')==32 and 'i<64' in code,'expected operations')
            meta={}
            cub,log=d.base.compile_only(lib,code,'-O3',record=meta)
            check(digest(cub)==meta['cubin_sha256'] and '0 bytes spill stores, 0 bytes spill loads' in log,'image')
            images[tag]=(cub,meta)
            print(tag,meta['cubin_sha256'],flush=True)
    return images

def collect(dev,es,meter,images):
    c=dev.call
    sh=65536
    funcs={}
    for key,(cub,meta) in images.items():
        f=dev.jit(es,cub)
        c('cuFuncSetAttribute',f,8,sh)
        a=d.i32()
        c('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(a),f,NT,C.c_size_t(sh))
        check(a.value==1,'CTA count')
        funcs[key]=f
    data=np.empty((BATCH,1+3*W),np.uint32)
    raw=d.memory(dev,es,data.nbytes+16384)
    out=d.u64(raw.value+8192)
    guards=np.empty(8192,np.uint8)
    c('cuMemsetD8_v2',raw,0x6d,C.c_size_t(data.nbytes+16384))
    def run(tag,mode,bad=False):
        kind,chunk=MODES[mode]
        check(PARTS%chunk==0,'even stripes')
        a,b=(A,B) if tag=='int8' else (0x22222222,)*2
        n=1 if bad else BATCH
        args=[d.u64(out.value),d.u32(kind),d.u32(chunk),d.u32(0 if bad else a),d.u32(b),
              d.u32(0x44444444),d.u32(0x38383838)]
        argv=(d.ptr*len(args))(*(C.addressof(k) for k in args))
        start=time.perf_counter()
        c('cuMemsetD8Async',out,0,C.c_size_t(data.nbytes),dev.stream)
        c('cuEventRecord',dev.start,dev.stream)
        for i in range(n):
            args[0].value=out.value+i*data.strides[0]
            c('cuLaunchKernel',funcs[tag],SM,1,1,NT,1,1,sh,dev.stream,argv,None)
        c('cuEventRecord',dev.end,dev.stream)
        c('cuEventSynchronize',dev.end)
        ms=C.c_float()
        c('cuEventElapsedTime',d.ref(ms),dev.start,dev.end)
        check(0<ms.value<550,'timing')
        c('cuMemcpyDtoH_v2',d.ptr(data.ctypes.data),out,C.c_size_t(data.nbytes))
        for p in (raw.value,out.value+data.nbytes):
            c('cuMemcpyDtoH_v2',d.ptr(guards.ctypes.data),d.u64(p),C.c_size_t(8192))
            check(np.all(guards==0x6d),'guard')
        g=data[:n,1:].reshape(n,W,3)
        counts=g[:,:,0]
        check(np.all(data[:n,0]==(ALL if kind==2 else 0)),'atomic count')
        check(np.all(counts>=chunk) and np.all(counts%chunk==0) and np.all(counts.sum(1)==ALL),'total parts')
        check(np.all(counts==PARTS) or kind==2,'fixed distribution')
        # Each per-warp sum is unsigned 32 bit. Check the aggregate modulo 2^32.
        check(np.all(g[:,:,1].sum(1)%2**32==(ALL*(ALL-1)//2)%2**32),'index sum')
        check(np.all(g[:,:,2]==(0 if bad else 0xffffffff)),'lane check')
        wall=time.perf_counter()-start
        return dict(tag=tag,mode=mode,ms=ms.value,wall=wall,n=n,minimum=int(counts.min()),
                    maximum=int(counts.max()),spread=float(counts.std()),**meter.sample())
    outdata=dict(negative=[],screen=[],confirm=[],selection={})
    for tag in TAGS:
        for mode in MODES:
            run(tag,mode,True)
            outdata['negative'].append([tag,mode,0])
            run(tag,mode)
    print('queue and lane controls OK',flush=True)
    deadline=time.perf_counter()+100
    for seed in (830001,830003):
        rng=random.Random(seed)
        for tag in TAGS[::(1 if seed==830001 else -1)]:
            order=list(MODES)
            rng.shuffle(order)
            for j in range(5):
                for mode in order[j:]+order[:j]:
                    outdata['screen'].append(dict(seed=seed,**run(tag,mode)))
    for tag in TAGS:
        scores={m:sum(k['wall'] for k in outdata['screen'] if k['tag']==tag and k['mode']==m)
                for m in ('q1','q4','q16')}
        outdata['selection'][tag]=min(scores,key=scores.get)
    print('fixed selection',outdata['selection'],flush=True)
    for i,seed in enumerate(SEEDS):
        rng=random.Random(seed)
        for tag in TAGS[::(1 if i%2==0 else -1)]:
            orders=list(permutations(('static','block',outdata['selection'][tag])))
            rng.shuffle(orders)
            for order in orders:
                for mode in order:
                    check(time.perf_counter()<deadline,'queue time budget')
                    outdata['confirm'].append(dict(seed=seed,**run(tag,mode)))
        if i%5==4:print('holdout schedules',i+1,flush=True)
    return outdata

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('--device',type=Path)
    a=p.parse_args()
    check(not a.device or not a.device.exists(),'fresh file')
    images=prepare(a.nvrtc)
    if not a.device:return
    info=d.gpu()
    check(info['driver']=='595.79' and info['gpu']=='NVIDIA GeForce RTX 5090 D v2','device')
    obj=dict(gpu=info['gpu'],driver=info['driver'],profiles={k:m for k,(_,m) in images.items()},
             ops_per_launch={k:ALL*64*32*(8192 if k=='int8' else 32768) for k in TAGS})
    with ExitStack() as es:
        meter=d.Meter(es)
        obj['idle']=d.wait_idle(meter,110)
        dev=d.Device(es)
        check(dev.nsm==SM,'SM count')
        obj.update(collect(dev,es,meter,images))
        obj['last']=meter.sample()
    print('GPU DONE',flush=True)
    with a.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(obj,allow_nan=False,separators=(',',':')).encode(),compresslevel=3,mtime=0))

if __name__=='__main__':main()
