"""REJECTED timing control. Its release stamp can precede another warp's arrival.
Use k780_release26.py for measurements. Retained only to reproduce the negative control.
No sleep, delay kernels, physical scheduler assumptions or profile permissions.
"""
from contextlib import ExitStack
import ctypes as C
from pathlib import Path
import os,random,tempfile,time
import numpy as np
import k780_issue as issue
import k780_tile25 as tile
from k780_issue import r,d,N,check,digest,guard

PREFIX=(4096,5120,5632,6144,7168,8192)
POST=1536
MASKS=(15,85,51,105,23,45)
REPS=8
KIND=('int8','fp4')


def fun(kind):
    code=issue.arm('i8' if kind==0 else 'fp4','8')
    a=code.index('    #pragma unroll 1')
    b=code.index('    __syncthreads();',a)
    body=code[a:b]
    typ='int' if kind==0 else 'float'
    factor=32 if kind==0 else 64
    arg='ii' if kind==0 else 'ff'
    return f'''
__device__ __forceinline__ int calc{kind}(unsigned iters,unsigned a,unsigned b,unsigned meta,unsigned scale){{
    {typ} acc[8][4]={{}};
{body}
    int good=1;
    #pragma unroll
    for(int i=0;i<32;i++)good &= acc[i/4][i%4]==iters*(32/8)*{factor};
    return good;
}}
'''


def source():
    return fun(0)+fun(1)+r'''
__device__ __forceinline__ int work(int mode,unsigned n,unsigned ii,unsigned ff,unsigned m,unsigned sc,unsigned bad,float one) {
    if(mode==0)return calc0(n,bad?0:ii,ii,m,sc);
    if(mode==1)return calc1(n,bad?0:ff,ff,m,sc);
    float z[8]={};
    float x=bad?0.f:one+(threadIdx.x&1);
    #pragma unroll 1
    for(int j=0;j<n*4;j++){
        #pragma unroll
        for(int k=0;k<32;k++)
            asm volatile("fma.rn.f32 %0,%1,%1,%0;":"+f"(z[k%8]):"f"(x));
    }
    int ok=1;
    #pragma unroll
    for(int j=0;j<8;j++)ok&=z[j]==n*16*((threadIdx.x&1)?4:1);
    return ok;
}
__device__ __forceinline__ unsigned long long stamp(){
    unsigned long long x;
    asm volatile("mov.u64 %0, %%globaltimer;":"=l"(x)::"memory");return x;
}
extern "C" __global__ __launch_bounds__(256,1)
void probe(unsigned long long *dst,const unsigned *cfg,unsigned n,unsigned n2,unsigned pre,unsigned post,
           unsigned ii,unsigned ff,unsigned meta,unsigned scale,unsigned bad,float one){
    unsigned sm,sm2;
    asm volatile("mov.u32 %0, %%smid;":"=r"(sm));
    if(sm>=512)return;
    unsigned w=threadIdx.x/32,bit=1u<<w,desc=cfg[sm],first=desc&255,next=(desc>>8)&255;
    int a=first&bit?pre:2,b=next&bit?post:2;
    __syncthreads();
    unsigned long long t0=stamp();
    int ok1=work(a,n,ii,ff,meta,scale,bad,one);
    unsigned mask1=__ballot_sync(0xffffffffu,ok1);
    unsigned long long t1=stamp();
    __syncthreads();
    unsigned long long t2=stamp();
    int ok2=work(b,n2,ii,ff,meta,scale,bad,one);
    unsigned mask2=__ballot_sync(0xffffffffu,ok2);
    unsigned long long t3=stamp();
    asm volatile("mov.u32 %0, %%smid;":"=r"(sm2));
    if((threadIdx.x&31)==0) {
        dst+=(blockIdx.x*8+w)*8;
        dst[0]=sm;dst[1]=sm2;dst[2]=desc;dst[3]=((unsigned long long)mask1<<32)|mask2;
        dst[4]=t0;dst[5]=t1;dst[6]=t2;dst[7]=t3;
    }
}
'''


def build(lib,args,tmp):
    cub,m=r.build_one(lib,source(),256,65536,no_cache=True)
    lines=issue.sass(args,cub,tmp)
    m['insns']={op:sum(s.startswith(op) for s in lines) for op in ('IMMA.','OMMA.','FFMA','BAR.')}
    print(m['regs'],m['loads'],m['stores'],m['insns'],flush=True)
    check(m['stores']==m['loads']==0 and m['insns']['IMMA.']==m['insns']['OMMA.']==m['insns']['FFMA']==64,'arithmetic')
    return cub,m


def plan():
    rng=random.Random(262211)
    for rep in range(REPS):
        cases=[(p,t,n) for p in (0,1,2) for t in (0,1) for n in PREFIX]
        rng.shuffle(cases)
        for p,t,n in cases:
            seed=rng.randrange(2**31)
            mask=MASKS[rep%len(MASKS)]
            if rep&1:mask^=255
            flip=rng.randrange(2)
            for f in (flip,flip^1):yield rep,p,t,n,seed,mask,f


def mapping(ids,mask,seed,flip):
    a=list(ids)
    random.Random(seed).shuffle(a)
    group=set(a[:N//2])
    return np.array([mask+256*(mask if (i in group)^flip else (mask^255)) for i in range(512)],'<u4')


def collect(args,bins):
    with ExitStack() as es:
        dev,meter,out=issue.enter(es,args)
        tile.device_free()
        loop=d.Loop(dev,es,*bins)
        check(loop.blocks==N,'occupancy')
        out.update(image=bins[1],rows=[],controls=[],post=POST)
        host=np.empty((N,8,8),'<u8')
        dst=d.memory(dev,es,host.nbytes)
        cfg=d.memory(dev,es,2048)
        c=dev.call
        def call(p,t,n,table,bad=0):
            vals=[dst,cfg]+[d.u32(x) for x in (n,POST,p,t,0x01010101,0x22222222,0x44444444,0x38383838,bad)]+[C.c_float(1.)]
            argv=(d.ptr*len(vals))(*(C.addressof(v) for v in vals))
            c('cuMemcpyHtoD_v2',cfg,d.ptr(table.ctypes.data),C.c_size_t(2048))
            c('cuMemsetD8Async',dst,0xa5,C.c_size_t(host.nbytes),dev.stream)
            ms=d.interval(dev,loop.func,N,256,65536,argv,1)
            c('cuMemcpyDtoH_v2',d.ptr(host.ctypes.data),dst,C.c_size_t(host.nbytes))
            sm=host[:,0,0]
            check(len(np.unique(sm))==N and np.all(sm<512) and np.all(host[:,:,:2]==sm[:,None,None]),'SM coverage')
            check(np.all(host[:,:,2]==table[sm,None]) and np.all(host[:,:,3]==(0 if bad else 2**64-1)),'lane result')
            q=host[np.argsort(sm),:,4:].astype(np.int64)
            q-=q.min()
            check(np.all(np.diff(q,axis=2)>=0) and np.max(q)<100000000,'timer order')
            return sorted(map(int,sm)),q,round(ms*1e6)
        for p in (0,1,2):
            for t in (0,1):
                for bad in (1,0):
                    ids,q,ns=call(p,t,1024,np.full(512,0x0f0f,'<u4'),bad)
                    out['controls'].append([p,t,bad,ns])
        out['ids']=ids
        print('Crossover positive and negative checks passed',flush=True)
        import base64
        for j,cfgrow in enumerate(plan()):
            if j%30==0:guard()
            rep,p,t,n,seed,mask,f=cfgrow
            table=mapping(ids,mask,seed,f)
            got,q,ns=call(p,t,n,table)
            check(got==ids,'SM identity')
            raw=base64.b64encode(q.astype('<u4').tobytes()).decode('ascii')
            out['rows'].append(dict(plan=cfgrow,ns=ns,stamps=raw,meter=meter.sample()))
            if j%144==143:print(j+1,'launches',flush=True)
        guard()
        tile.device_free()
        r.write_new(args.device,out)


if __name__=='__main__':
    args=r.parse(__doc__)
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        bins=build(issue.tools(args),args,tmp)
    if args.device:collect(args,bins)
