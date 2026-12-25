"""Fresh split-event pairs, then fixed-work sustained synthetic writeback controls.
All output slots are compared with the baseline. No job/target logic.
Offline compilation by default. --device requires an idle GPU at a 400 W setting.
"""
from pathlib import Path
from contextlib import ExitStack
from itertools import permutations
import argparse, gzip, json, os, time, random
import k780_exit as x
from k780_tailstudy import C, d, check, digest, verify_guards, build_one, read

PAIRS=[923011+2*i for i in range(30)]
LONG=[925019+2*i for i in range(16)]
TAGS=('upstream','barrier','warp4')
ORIGINAL='''    #pragma unroll
    for (int j=0; j<16; j++) p.ids[(tile*16+j)*NT + threadIdx.x] = trace[j*NT + threadIdx.x];'''
# All 32 lanes of a warp participate. Four adjacent words per lane replace
# four scalar row writes. Never read another warp's slot.
VEC=r'''    __syncwarp();
    #pragma unroll
    for(int group=0;group<4;group++){
      const int lane=threadIdx.x%32, base=(threadIdx.x/32)*32;
      int index=(4*group+lane/8)*NT+base+(lane%8)*4;
      unsigned r0,r1,r2,r3;
      asm volatile("ld.shared.v4.u32 {%0,%1,%2,%3}, [%4];"
        : "=r"(r0),"=r"(r1),"=r"(r2),"=r"(r3) : "r"(sa(trace+index)) : "memory");
      asm volatile("st.global.v4.u32 [%0], {%1,%2,%3,%4};"
        :: "l"(p.ids+tile*16*NT+index),"r"(r0),"r"(r1),"r"(r2),"r"(r3) : "memory");
    }
    __syncwarp();'''

def prepare(src,dll,folder):
    prefix,images,marker=x.prepare(src,dll,folder)
    prior=read('k780_exit.json.gz')
    check(all(digest(v[0])==prior['images'][k] for k,v in images.items()),'same images')
    check(digest(marker[0])==prior['marker']['cubin_sha256'],'same sentinel')
    code,nt,sh=d.render(d.upstream(src),'upstream',None)
    check(code.count(ORIGINAL)==1,'unmodified baseline')
    ids=[(4*g+i%32//8)*nt+(i//32)*32+(i%8)*4+k for g in range(4) for i in range(nt) for k in range(4)]
    check(sorted(ids)==list(range(nt*16)),'vector bijection')
    with os.add_dll_directory(str(dll.resolve().parent)):
        lib=C.CDLL(str(dll.resolve()))
        for tag,body in zip(TAGS,(ORIGINAL,ORIGINAL+'\n    __syncthreads();',VEC)):
            cub,meta=build_one(lib,code.replace(ORIGINAL,body),nt,sh,no_cache=True)
            if tag=='upstream':check(cub==images[tag][0],'baseline drift')
            images[tag]=cub,meta
            print(tag,digest(cub),[meta[k] for k in ('regs','stores','loads')],flush=True)
    return prefix,images,marker

def continuous(dev,meter,images):
    out=[]
    deadline=time.perf_counter()+108
    with ExitStack() as stack:
        loops={k:d.Loop(dev,stack,*images[k]) for k in TAGS}
        check(all(v.blocks==170 for v in loops.values()),'grid')
        for seed in LONG:
            with ExitStack() as sub:
                data=d.Data(dev,sub,1360,65536,seed,'greedy')
                verify=verify_guards(dev,sub,data)
                check(data.p.ids%16==0,'alignment')
                data.clear()
                loops['upstream'].run(data)
                expected=verify().copy()
                for loop in loops.values():
                    data.clear()
                    loop.run(data,2)
                    verify(expected)
                    meter.sample()
                orders=list(permutations(TAGS))
                random.Random(seed).shuffle(orders)
                rows=[]
                for seq in orders:
                    for tag in seq:
                        check(time.perf_counter()<deadline,'time budget')
                        data.clear()
                        t0=time.perf_counter()
                        ms=loops[tag].run(data,8)
                        host=time.perf_counter()-t0
                        verify(expected)
                        rows.append(dict(tag=tag,ms=ms,host_s=host,**meter.sample()))
                out.append(dict(seed=seed,output=digest(expected),ops=data.ops,n=8,rows=rows))
                if len(out)%4==0:print('matrix holdout',len(out),flush=True)
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','nvrtc','inputs'):p.add_argument(k,type=Path)
    p.add_argument('--device',type=Path)
    a=p.parse_args()
    check(not a.device or not a.device.exists(),'fresh path')
    prefix,images,marker=prepare(a.source,a.nvrtc,a.inputs)
    if not a.device:return
    info=d.gpu()
    check(info['driver']=='595.79' and info['gpu']=='NVIDIA GeForce RTX 5090 D v2','device')
    o=dict(gpu=info['gpu'],driver=info['driver'],profiles={k:images[k][1] for k in TAGS})
    with ExitStack() as es:
        meter=d.Meter(es)
        o['idle']=d.wait_idle(meter,90)
        dev=d.Device(es)
        check(dev.nsm==170,'SM count')
        old=x.SEEDS
        try:
            x.SEEDS=PAIRS
            with ExitStack() as sub:o['replication']=x.collect(dev,sub,meter,prefix,images,marker)
        finally:x.SEEDS=old
        o['long']=continuous(dev,meter,images)
        o['last_sample']=meter.sample()
    print('GPU DONE',flush=True)
    with a.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(o,allow_nan=False,separators=(',',':')).encode(),compresslevel=3,mtime=0))

if __name__=='__main__':main()
