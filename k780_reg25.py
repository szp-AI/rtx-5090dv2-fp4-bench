"""No-wait, register-only upper screen. Equal 160x256x98304 work per CTA.
Exercises valid row/column coordinates, but uses repeated register values across K and tiles.
"""
from contextlib import ExitStack
import ctypes as C
from pathlib import Path
import os, random, tempfile, time
import numpy as np
import k780_issue as issue
from k780_issue import d, r, check, digest, guard, N

ITERS=3072
OPS=2621440*N*ITERS
DEPTH=16
TAGS=('0','2','4','6','8','10','12','14','16','20','12front','12back','10half','10whole')
SEEDS=(13,37)


def body(n,style):
    # n of 40 m16n8 output fragments per warp take scalar dot products.
    code=[]
    def emit_mma(i):
        code.append('asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 '
                    '{%0,%1,%2,%3},{%4,%5,%4,%5},{%6,%6},{%0,%1,%2,%3};" : '+
                    ','.join(f'"+r"(c[{i}][{h}])' for h in range(4))+
                    ' : "r"(a0),"r"(a1),"r"(bm));')
    def emit_dp():
        for i in range(n):
            for h in range(4):
                code.append(f'asm volatile("dp4a.u32.u32 %0,%1,%2,%0;" : "+r"(c[{i}][{h}]) : "r"(a{h//2}),"r"(b{h%2}));')
    done=n
    for q in range(9):
        target=40 if style=='front' or q==8 else n if style=='back' else n+(40-n)*q//8
        for i in range(done,target):emit_mma(i)
        done=target
        if q<8:emit_dp()
    return '#pragma unroll 1\nfor(unsigned k=0;k<it;++k){\n'+'\n'.join(code)+'\n}\n'


def generate(tag):
    text=body(20,'') if tag=='10half' else body(40,'') if tag=='10whole' else body(int(tag[:2]),tag[2:])
    if tag in ('10half','10whole'):
        how=4 if tag=='10half' else 2
        text=f'if(w<{how}){{\n'+text+'}else{\n'+body(0,'')+'}\n'
    return r'''
extern "C" __global__ __launch_bounds__(256,1)
void probe(unsigned *out,unsigned it,unsigned seed,unsigned bad){
  const unsigned l=threadIdx.x&31,w=threadIdx.x>>5;
  unsigned row=seed+blockIdx.x*11+w*17+l/4;
  unsigned col=seed*3+blockIdx.x*7+w*13;
  unsigned x0=1+row%47,x1=1+(row+8)%47;
  unsigned y0=1+(col+2*(l%4))%43,y1=1+(col+2*(l%4)+1)%43;
  unsigned ym=1+(col+l/4)%43;
  unsigned a0=(bad?0:x0)*0x01010101u,a1=x1*0x01010101u;
  unsigned bm=ym*0x01010101u,b0=y0*0x01010101u,b1=y1*0x01010101u;
  unsigned c[40][4]={};
''' + text + r'''
  // All four coordinates of every fragment compared separately.
  unsigned good=1;
  #pragma unroll
  for(int i=0;i<40;i++){
    good &= (c[i][0]==x0*y0*it*32u);
    good &= (c[i][1]==x0*y1*it*32u);
    good &= (c[i][2]==x1*y0*it*32u);
    good &= (c[i][3]==x1*y1*it*32u);
  }
  int count=__syncthreads_count(good);
  if(threadIdx.x==0)out[blockIdx.x]=count;
}
'''


def build(lib,args,tmp):
    bins={}
    for tag in TAGS:
        rec={}
        cub,log=d.base.compile_only(lib,generate(tag),'-O3',record=rec)
        lines=issue.sass(args,cub,tmp)
        counts=[sum(s.startswith(op) for s in lines) for op in ('IMMA.','IDP.','LDL','STL','LDG','LDS')]
        n=int(tag[:2])
        expect=[40-n,32*n] if tag not in ('10half','10whole') else [60,640] if tag=='10half' else [40,1280]
        import re
        regs=int(re.search(r'Used (\d+) registers',log)[1])
        print(tag,regs,counts,flush=True)
        check(counts[:2]==expect and not any(counts[2:]) and '0 bytes spill stores, 0 bytes spill loads' in log,(tag,counts,log))
        bins[tag]=cub,dict(regs=regs,nt=256,smem=65536,compile_audit=rec,sites=counts)
    return bins


def plan(seed):
    rng=random.Random(251973+seed)
    tags=list(TAGS)
    for i in range(4):
        rng.shuffle(tags)
        for j,order in enumerate((tags,tags[::-1])):
            for k in order:yield i*2+j,k


def collect(args,bins):
    with ExitStack() as es:
        dev,meter,out=issue.enter(es,args)
        loops={k:d.Loop(dev,es,*v) for k,v in bins.items()}
        check(all(x.blocks==N for x in loops.values()),'CTA count')
        out.update(images={k:v[1] for k,v in bins.items()},rows=[],controls=[],ops=OPS)
        buf=np.empty((DEPTH,N),'<u4')
        ptr=d.memory(dev,es,buf.nbytes)
        c=dev.call
        def run(tag,seed,n,bad):
            fn=loops[tag].func
            values=[d.u32(x) for x in (ITERS,seed,bad)]
            addrs=[d.u64(ptr.value+i*buf[0].nbytes) for i in range(n)]
            vec=[(d.ptr*4)(*(C.addressof(v) for v in [p]+values)) for p in addrs]
            c('cuMemsetD8Async',ptr,0xa5,C.c_size_t(buf.nbytes),dev.stream)
            start=time.perf_counter_ns()
            c('cuEventRecord',dev.start,dev.stream)
            for a in vec:c('cuLaunchKernel',fn,N,1,1,256,1,1,65536,dev.stream,a,None)
            c('cuEventRecord',dev.end,dev.stream)
            c('cuEventSynchronize',dev.end)
            elapsed=time.perf_counter_ns()-start
            m=C.c_float()
            c('cuEventElapsedTime',d.ref(m),dev.start,dev.end)
            check(0<m.value<550,'duration')
            met=meter.sample()
            c('cuMemcpyDtoH_v2',d.ptr(buf.ctypes.data),ptr,C.c_size_t(buf.nbytes))
            check(np.all(buf[:n]==(0 if bad else 256)) and np.all(buf[n:]==0xa5a5a5a5),(tag,bad,np.unique(buf)))
            return dict(key=tag,seed=seed,ns=round(m.value*1e6),wall=elapsed,meter=met,passed=int(buf[:n].sum()))
        for seed in SEEDS:
            guard()
            for tag in TAGS:
                for bad in (1,0):out['controls'].append(run(tag,seed,1,bad))
            print('All positive and negative controls passed',seed,flush=True)
            for j,(batch,tag) in enumerate(plan(seed)):
                if j%4==0:guard()
                q=run(tag,seed,DEPTH,0)
                out['rows'].append(dict(batch=batch,**q))
                if j%len(TAGS)==len(TAGS)-1:print(seed,batch,q['meter'],flush=True)
        guard()
        r.write_new(args.device,out)


if __name__=='__main__':
    args=r.parse(__doc__)
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        bins=build(issue.tools(args),args,tmp)
    if args.device:collect(args,bins)
