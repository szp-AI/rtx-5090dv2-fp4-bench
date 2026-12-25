"""Can separate CTAs overlap scalar dot and Tensor work? Fixed-work synthetic test."""
from contextlib import ExitStack
import ctypes as C
import os, random, re, tempfile, time
import numpy as np
import k780_issue as issue
import k780_reg25 as reg
from k780_issue import d, r, digest, N, check, guard

COUNT=12
TOTAL=reg.ITERS*N
OPS=TOTAL*2621440
ARMS=[(0,100),(170,100)]+[(p,x) for p in (17,34,51,68,85,102) for x in (25,40,55,70,85,100)]


def config(k,w):
    # Cyclic scatter of roles across CTA indices. steps are integers, including remainders.
    z=round(TOTAL*(k*w)/(k*w+(N-k)*100))
    a,b=divmod(z,max(k,1))
    c,e=divmod(TOTAL-z,max(N-k,1))
    check(a*k+b+c*(N-k)+e==TOTAL and max(a,c)+1<16000,'work')
    return k,a,b,c,e


def src():
    orig=reg.generate('10whole')
    orig=orig.replace('unsigned *out,unsigned it,unsigned seed,unsigned bad',
        'unsigned long long *out,unsigned cut,unsigned ds,unsigned dr,unsigned ms,unsigned mr,unsigned shift,unsigned seed,unsigned bad')
    orig=orig.replace('if(w<2){',r'''
  unsigned group=(blockIdx.x*73+shift)%170;
  unsigned it=group<cut ? ds+(group<dr) : ms+(group-cut<mr);
  unsigned sm;
  unsigned long long start,end;
  asm volatile("mov.u32 %0, %%smid;" : "=r"(sm));
  __syncthreads();
  asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(start)::"memory");
  if(group<cut){
''')
    orig=orig.replace('  // All four',r'''
  __syncthreads();
  asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(end)::"memory");
  // All four''')
    return orig.replace('if(threadIdx.x==0)out[blockIdx.x]=count;',r'''
  if(!threadIdx.x){
    out+=blockIdx.x*6;
    out[0]=sm;out[1]=group;out[2]=it;out[3]=count;out[4]=start;out[5]=end;
  }''')


def build(lib,args,tmp):
    rec={}
    cub,log=d.base.compile_only(lib,src(),'-O3',record=rec)
    lines=issue.sass(args,cub,tmp)
    sites=[sum(s.startswith(op) for s in lines) for op in ('IMMA.','IDP.','LDL','STL','LDG','LDS')]
    print(sites,flush=True)
    check(sites==[40,1280,0,0,0,0] and '0 bytes spill stores, 0 bytes spill loads' in log,log)
    return cub,dict(compile_audit=rec,nt=256,smem=65536,regs=int(re.search(r'Used (\d+) registers',log)[1]),sites=sites)


def plan(hold=None):
    rng=random.Random(250004 if hold is None else 250005)
    arms=list(ARMS) if hold is None else [(0,100),tuple(hold)]
    for i in range(3 if hold is None else 8):
        seed=rng.randrange(10,2000)
        shift=rng.randrange(N)
        rng.shuffle(arms)
        for j,v in enumerate((arms,arms[::-1])):
            for tag in v:yield i*2+j,tag,seed,(shift+j*85)%N


def choose(rows):
    return min(ARMS[2:],key=lambda a:sum(x['ns'] for x in rows if tuple(x['tag'])==a))


def collect(args,bins):
    with ExitStack() as es:
        dev,meter,out=issue.enter(es,args)
        loop=d.Loop(dev,es,*bins)
        check(loop.blocks==N,'occupancy')
        out.update(image=bins[1],ops=OPS,pilot=[],hold=[],controls=[])
        c=dev.call
        buf=np.empty((COUNT,N,6),'<u8')
        raw=d.memory(dev,es,buf.nbytes)
        addrs=[d.u64(raw.value+i*buf[0].nbytes) for i in range(COUNT)]
        def run(batch,tag,seed,shift,bad=False):
            cut,ds,dr,ms,mr=config(*tag)
            vals=[d.u32(x) for x in (cut,ds,dr,ms,mr,shift,seed,bad)]
            vec=[(d.ptr*9)(*(C.addressof(v) for v in [p]+vals)) for p in addrs]
            c('cuMemsetD8Async',raw,0xa5,C.c_size_t(buf.nbytes),dev.stream)
            t=time.perf_counter_ns()
            c('cuEventRecord',dev.start,dev.stream)
            for argv in vec:c('cuLaunchKernel',loop.func,N,1,1,256,1,1,65536,dev.stream,argv,None)
            c('cuEventRecord',dev.end,dev.stream)
            c('cuEventSynchronize',dev.end)
            wall=time.perf_counter_ns()-t
            m=C.c_float()
            c('cuEventElapsedTime',d.ref(m),dev.start,dev.end)
            check(0<m.value<550,'duration')
            met=meter.sample()
            c('cuMemcpyDtoH_v2',d.ptr(buf.ctypes.data),raw,C.c_size_t(buf.nbytes))
            sm,group,it,count,start,end=buf.transpose(2,0,1)
            expect=(np.arange(N)*73+shift)%N
            mask=expect<cut
            check(np.all(group==expect) and np.all(it==np.where(mask,ds+(expect<dr),ms+(expect-cut<mr))) and
                np.all(it.sum(axis=1)==TOTAL) and np.all(count==(0 if bad else 256)),'validation')
            check(np.all(end>start),'timer')
            origin=start.min(axis=1)
            def elapsed(take):
                if not np.any(take):return None
                return (end[:,take].max(axis=1)-origin).tolist()
            return dict(batch=batch,tag=tag,seed=seed,shift=shift,wall=wall,ns=round(m.value*1e6),meter=met,
                        unique=[len(np.unique(x)) for x in sm],passed=int(count.sum()),it=it.sum(axis=1).tolist(),
                        dot=elapsed(mask),mma=elapsed(~mask),skew=(start.max(axis=1)-origin).tolist())
        for tag in ((0,100),(170,100),(68,55)):
            for bad in (True,False):out['controls'].append(run(-1,tag,75,93,bad))
        for stage in ('pilot','hold'):
            for j,arm in enumerate(plan(out.get('chosen'))):
                if j%5==0:guard()
                out[stage].append(run(*arm))
                if j%38==37:print(stage,j+1,out[stage][-1]['meter'],flush=True)
            if stage=='pilot':
                out['chosen']=choose(out[stage])
                print('Selected',out['chosen'],flush=True)
        guard()
        r.write_new(args.device,out)


if __name__=='__main__':
    args=r.parse(__doc__)
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        bins=build(issue.tools(args),args,tmp)
    if args.device:collect(args,bins)
