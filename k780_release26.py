"""Within-CTA history crossover, or --layout to compare balanced and concentrated masks.
The generated device binary is identical for both sweeps.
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


def fun(mode):
    kind=mode%2
    chains=8 if mode<2 else 1
    code=issue.arm('i8' if kind==0 else 'fp4',str(chains))
    a=code.index('    #pragma unroll 1')
    b=code.index('    __syncthreads();',a)
    body=code[a:b]
    typ='int' if kind==0 else 'float'
    factor=32 if kind==0 else 64
    return f'''
__device__ __forceinline__ int calc{mode}(unsigned iters,unsigned a,unsigned b,unsigned meta,unsigned scale){{
    {typ} acc[{chains}][4]={{}};
{body}
    int good=1;
    #pragma unroll
    for(int i=0;i<{chains}*4;i++)good &= acc[i/4][i%4]==iters*(32/{chains})*{factor};
    return good;
}}
'''


def source():
    return ''.join(map(fun,range(4)))+r'''
__device__ __forceinline__ int work(int mode,unsigned n,unsigned ii,unsigned ff,unsigned m,unsigned sc,unsigned bad,float one) {
    if(mode==0)return calc0(n,bad?0:ii,ii,m,sc);
    if(mode==1)return calc1(n,bad?0:ff,ff,m,sc);
    if(mode==3)return calc2(n,bad?0:ii,ii,m,sc);
    if(mode==4)return calc3(n,bad?0:ff,ff,m,sc);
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
    int a=first&bit?pre:2,b=next&bit?(post>=2?post+1:post):2;
    __syncthreads();
    unsigned long long t0=stamp();
    int ok1=work(a,n,ii,ff,meta,scale,bad,one);
    unsigned mask1=__ballot_sync(0xffffffffu,ok1);
    unsigned long long t1=stamp();
    // Force the second read to depend on the CTA reduction. A plain
    // BAR.SYNC.DEFER_BLOCKING followed by CS2R recorded early reads here.
    unsigned votes=__syncthreads_count(ok1);
    unsigned long long t2;
    asm volatile("{ .reg .pred pass; setp.eq.u32 pass, %1, %2; "
                 "@pass mov.u64 %0, %%globaltimer; @!pass mov.u64 %0, 0; }"
                 : "=l"(t2) : "r"(votes),"r"(bad?0u:256u) : "memory");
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
    check(m['stores']==m['loads']==0 and m['insns']['IMMA.']==m['insns']['OMMA.']==128 and m['insns']['FFMA']==64,'arithmetic')
    m['macs']=[s for s in lines if s.startswith(('IMMA.','OMMA.'))]
    m['order']=[[j,s] for j,s in enumerate(lines) if any(k in s for k in ('GLOBALTIMER','BAR.','VOTE','REDUX'))]
    check(any('BAR.RED.POPC' in s for s in lines),'missing barrier reduction')
    return cub,m


def plan():
    rng=random.Random(262211)
    for rep in range(REPS):
        cases=[(p,t,n) for p in (0,1,2) for t in (0,1,2,3) for n in PREFIX]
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


def layout_plan():
    # Each code packs the pre-mask above a two-bit set in its bottom nibble.
    rng=random.Random(264399)
    for rep,low in enumerate((5,12,6,9,3,10)):
        cases=[(p,t,n) for p in (0,1,2) for t in (0,1,2,3) for n in (4096,5120,7168)]
        rng.shuffle(cases)
        for p,t,n in cases:
            seed=rng.randrange(2**31)
            code=((15 if rng.randrange(2) else 240)<<4)|low
            a,b=rng.randrange(2),2+rng.randrange(2)
            groups=[(a,a^1),(b,b^1,b^1,b)]
            rng.shuffle(groups)
            for group in groups:
                for flag in group:yield rep,p,t,n,seed,code,flag


def layout_table(ids,code,seed,flag):
    pre,low=divmod(code,16)
    wide=low|((15^low)<<4)
    narrow=low|(low<<4)
    seq=list(ids)
    random.Random(seed).shuffle(seq)
    chosen=set(seq[:N//2])
    return np.array([pre+256*(wide if flag==2 or (flag<2 and bool((i in chosen)^flag)) else narrow)
                     for i in range(512)],'<u4')


def collect(args,bins,layout=False):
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
            check(np.all(q[:,:,1].max(1)<=q[:,:,2].min(1)),'early CTA timestamp')
            check(q.max()<=round(ms*1e6)+1024,'event containment')
            return sorted(map(int,sm)),q,round(ms*1e6)
        for p in (0,1,2):
            for t in (0,1,2,3):
                for bad in (1,0):
                    ids,q,ns=call(p,t,1024,np.full(512,0x0f0f,'<u4'),bad)
                    out['controls'].append([p,t,bad,ns])
        out['ids']=ids
        print('Crossover positive and negative checks passed',flush=True)
        import base64
        if layout:out['layout']=True
        for j,cfgrow in enumerate(layout_plan() if layout else plan()):
            if j%30==0:guard()
            rep,p,t,n,seed,mask,f=cfgrow
            table=(layout_table if layout else mapping)(ids,mask,seed,f)
            got,q,ns=call(p,t,n,table)
            check(got==ids,'SM identity')
            raw=base64.b64encode(q.astype('<u4').tobytes()).decode('ascii')
            out['rows'].append(dict(plan=cfgrow,ns=ns,stamps=raw,meter=meter.sample()))
            if j%144==143:print(j+1,'launches',flush=True)
        guard()
        tile.device_free()
        r.write_new(args.device,out)


if __name__=='__main__':
    import sys
    layout='--layout' in sys.argv
    if layout:sys.argv.remove('--layout')
    args=r.parse(__doc__)
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        bins=build(issue.tools(args),args,tmp)
    if args.device:collect(args,bins,layout)
