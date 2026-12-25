"""R25 follow-up: staged 16-byte async copies, grouped matrix loads, exact same full output/folds.
All input panels are distinct, using the same 17 by 10 tile grid. Standalone arithmetic only.
"""
import ctypes as C
from contextlib import ExitStack
import os,random,tempfile,time,re
import numpy as np
import k780_split25 as s
import k780_issue as issue
from k780_issue import N,guard,check,d,r,digest

PILOT=(252467,252493)
HOLD=(252509,252521,252529,252533)
TAGS=('grid0','grid96','a0','x0','x2','x4','x5','x6','x8','x10','x12','a8')
REPEAT=48
OPS=N*2621440*s.STEPS
HEAD=r'''
using U=unsigned;
__device__ __forceinline__ U ptr(const U* a){return (U)__cvta_generic_to_shared(a);}
__device__ __forceinline__ U rd(const U *a){
    U x;
    asm volatile("ld.shared.u32 %0,[%1];":"=r"(x):"r"(ptr(a)):"memory");
    return x;
}
__device__ __forceinline__ int sw(int x){return ROT ? (x^((x&32)>>3)) : x;}
__device__ __forceinline__ void copy(U *dst, const U *a, const U *b){
    int t=threadIdx.x;
    #pragma unroll
    for(int z=0;z<4;z++){
        int q=t+256*z;
        if(q<832){
            const U *from=q<320 ? (a+4*q) : (b+4*(q-320));
            asm volatile("cp.async.cg.shared.global [%0],[%1],16;"::"r"(ptr(dst+sw(4*q))),"l"(from):"memory");
        }
    }
    asm volatile("cp.async.commit_group;":::"memory");
}
__device__ __forceinline__ void load4(U (&v)[4],const U *x){
    asm volatile("ldmatrix.sync.aligned.m8n8.x4.shared.b16 {%0,%1,%2,%3},[%4];"
       :"=r"(v[0]),"=r"(v[1]),"=r"(v[2]),"=r"(v[3]):"r"(ptr(x)):"memory");
}
extern "C" __global__ __maxnreg__(244)
void interleave23(const U* planes,U* out,U* trace,int steps){
    __shared__ U stage[2][416*8];
    __shared__ U fold[16][256];
    if(blockDim.x!=256 || steps<64 || steps>512 || steps%4) return;
    const int t=threadIdx.x,w=t/32,l=t%32,r=(w/4)*80+l/4,col=(w%4)*64;
    const U *left=planes+(blockIdx.x/10)*steps*1280;
    const U *right=planes+17*steps*1280+(blockIdx.x%10)*steps*2048;
    U acc[5][8][4]={};
    copy(stage[0],left,right);
    asm volatile("cp.async.wait_group 0;":::"memory");
    __syncthreads();
    #pragma unroll 1
    for(int k=0;k<steps;k++){
        if(k+1<steps) copy(stage[(k+1)&1],left+(k+1)*1280,right+(k+1)*2048);
        U* a=stage[k&1];U* b=a+1280;
        U bv4[4][4];
        #pragma unroll
        for(int p=0;p<4;p++){
            int y=col+16*p+(l&7)+8*(l/16);
            load4(bv4[p],b+sw(y*8+4*((l/8)%2)));
        }
'''
MMA=r'''
        {
            constexpr int i=ROW;
            U av4[4];
            int row=(w/4)*80+i*16+(l&15);
            load4(av4,a+sw(8*row+4*(l/16)));
            #pragma unroll
            for(int j=D/5+(i<D%5);j<8;j++){
                asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 "
                  "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};"
                  :"+r"(acc[i][j][0]),"+r"(acc[i][j][1]),"+r"(acc[i][j][2]),"+r"(acc[i][j][3])
                  :"r"(av4[0]),"r"(av4[1]),"r"(av4[2]),"r"(av4[3]),
                   "r"(bv4[j/2][(j%2)*2]),"r"(bv4[j/2][(j%2)*2+1]));
            }
        }
'''
DOT=r'''
        {
            constexpr int q=PART;
            U bv[6];
            #pragma unroll
            for(int j=0;j<(D+4)/5;j++){
                int y=(col+8*j+2*(l%4))*8+q;
                bv[2*j]=rd(b+sw(y));bv[2*j+1]=rd(b+sw(y+8));
            }
            #pragma unroll
            for(int i=0;i<5;i++){
                int x=(r+i*16)*8+q;
                U av[2]={rd(a+sw(x)),rd(a+sw(x+64))};
                #pragma unroll
                for(int j=0;j<D/5+(i<D%5);j++){
                    #pragma unroll
                    for(int h=0;h<4;h++)
                        asm volatile("dp4a.u32.u32 %0,%1,%2,%0;":"+r"(acc[i][j][h]):"r"(av[h/2]),"r"(bv[2*j+h%2]));
                }
            }
        }
'''


def source(tag):
    if tag.startswith('grid'):return s.source(tag[4:],True)
    n=int(tag[1:])
    q=f'constexpr int D={n},ROT={int(tag[0]=="x")};\n'+HEAD
    for j in range(8):
        for i,slot in enumerate((0,2,4,6,7)):
            if j==slot:q+=MMA.replace('ROW',str(i))
        if n:q+=DOT.replace('PART',str(j))
    tail=s.TAIL[s.TAIL.index('        if((k&3)==3)'):]
    return q+tail.replace('        __syncthreads();','        asm volatile("cp.async.wait_group 0;":::"memory");\n        __syncthreads();')


def build(lib,args,tmp):
    bins={}
    for tag in TAGS:
        rec={}
        cub,log=d.base.compile_only(lib,source(tag),'-O3',record=rec)
        reg=int(re.search(r'Used (\d+) registers',log)[1])
        lines=issue.sass(args,cub,tmp)
        counts={k:sum(bool(re.search(r'\b'+k+r'\b',l)) for l in lines)
                for k in ['IMMA','IDP','LDGSTS','LDSM','LDL','STL']}
        check('43008 bytes smem' in log,'shared memory')
        ok='0 bytes spill stores, 0 bytes spill loads' in log
        if not tag.startswith('grid'):
            n=int(tag[1:])
            check(counts['LDSM']>=9 and counts['LDGSTS']>0 and counts['IMMA']%(40-n)==0 and
                  counts['IDP']*(40-n)==counts['IMMA']*32*n,(tag,counts))
        print(tag,reg,ok,counts,flush=True)
        bins[tag]=cub,dict(audit=rec,regs=reg,sites=counts,ok=ok)
    return bins


def order(seed,tags):
    rng=random.Random(seed+2736)
    names=list(tags)
    for i in range(3):
        rng.shuffle(names)
        for j,seq in enumerate((names,names[::-1])):
            for tag in seq:yield i*2+j,tag


def device_free():
    import subprocess
    # Do not retain or publish process names, IDs or paths.
    others=set()
    ids=subprocess.check_output([str(d.SYS/'nvidia-smi.exe'),'--query-compute-apps=pid','--format=csv,noheader'],text=True,timeout=8)
    for line in ids.splitlines():
        if line.strip().isdigit():others.add(int(line))
    guard(others)


def collect(args,bins):
    gold={}
    for seed in PILOT+HOLD:
        a,b=s.panels(seed)
        gold[seed]=s.reference(a,b)
        print('Full host reference ready',seed,flush=True)
    del a,b
    with ExitStack() as es:
        dev,meter,out=issue.enter(es,args)
        device_free()
        mods={k:s.module(dev,es,*v) for k,v in bins.items() if v[1]['ok']}
        out.update(images={k:v[1] for k,v in bins.items()},pilot=[],hold=[],references={},ops=OPS)
        def stage(seed,tags,where):
            guard()
            a,b=s.panels(seed)
            values,fold=gold[seed]
            out['references'][seed]=[digest(v) for v in (a,b,values,fold)]
            with ExitStack() as ts:
                guard()
                src=d.memory(dev,ts,a.nbytes+b.nbytes)
                s.upload(dev,src,a);s.upload(dev,src,b,a.nbytes)
                dev.call('cuCtxSynchronize')
                dst,tr=s.Output(dev,ts,values),s.Output(dev,ts,fold)
                steps=d.u32(s.STEPS)
                vec=(d.ptr*4)(*(C.addressof(v) for v in (src,dst.ptr,tr.ptr,steps)))
                def test(tag,n):
                    dst.clear();tr.clear()
                    start=time.perf_counter_ns()
                    ms=d.interval(dev,mods[tag],N,256,0,vec,n)
                    wall=time.perf_counter_ns()-start
                    met=meter.sample()
                    dst.verify();tr.verify()
                    return dict(key=tag,seed=seed,n=n,ns=round(ms*1e6),wall=wall,meter=met)
                for tag in tags:test(tag,1)
                print('CPU verified',seed,tags,flush=True)
                for j,(idx,tag) in enumerate(order(seed,tags)):
                    if j%4==0:guard()
                    out[where].append(dict(batch=idx,**test(tag,REPEAT)))
        for seed in PILOT:stage(seed,list(mods),'pilot')
        total=lambda t:sum(x['ns'] for x in out['pilot'] if x['key']==t)
        chosen=out['chosen']=[min((t for t in mods if not t.startswith('grid') and (t[1:]=='0')==pure),key=total)
                              for pure in (True,False)]
        print('Selected',chosen,flush=True)
        for seed in HOLD:stage(seed,['grid0','grid96']+chosen,'hold')
        guard()
        device_free()
        r.write_new(args.device,out)


if __name__=='__main__':
    args=r.parse(__doc__)
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        bins=build(issue.tools(args),args,tmp)
    if args.device:collect(args,bins)
