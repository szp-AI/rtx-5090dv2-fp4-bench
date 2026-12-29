"""Paired four-input trial of CTA fences, with and without full-warp timing."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
from itertools import permutations
import sys,json
HOME=Path(__file__).resolve().parent
ROOT=HOME.parent if (HOME.parent/'r69').is_dir() else HOME.parent/'release'
def pin(f,h):
    b=f.read_bytes()
    if not f.is_file() or f.is_symlink() or sha256(b).hexdigest()!=h:raise ValueError('digest '+f.name)
    return b
R69='dc5b7973f6c141e27f0567d59217e5ee8b0423110780ea09af3f41d3838b2cba'
for line in pin(ROOT/'r69/SHA256SUMS',R69).decode('ascii').splitlines():
    h,k=line.split('  ')
    if Path(k).name!=k:raise ValueError('name')
    pin(ROOT/'r69'/k,h)
pin(ROOT/'r64/power_interval.py','194d398170336292bae73f7e7b29e56d32fc6be0e77d3cc31d678f1f00f6c7e5')
sys.path[:0]=[str(ROOT/'r69'),str(ROOT/'r64')]
import shapes69 as a,review69
from shapes69 import encoded,digest,need,replace,WORDS,LOGICAL,STRIDE,SHOTS,THRESHOLD
LABELS=['q0','b2','u4','t2','d2','s4','aa','u2','b4','p2','s2','t4']
N=len(LABELS)
OFFSET=24
REPS=4
WARPS=8160
WIDTHS=[2,4]

def source():
    # Keep all matrix code and four-shot address arithmetic from the earlier layout.
    original=a.dynamic()
    x=original.index('// Instrumentation uses')
    y=original.index('extern "C" __global__',x)
    kernel=original[:x]+r'''
struct Point {
    unsigned sm0,sm1;
    unsigned long long t,cycle;
};
__device__ __forceinline__ Point read_point(){
    Point r;
    asm volatile("mov.u32 %0, %%smid;\n\t"
                 "mov.u64 %1, %%globaltimer;\n\t"
                 "mov.u64 %2, %%clock64;\n\t"
                 "mov.u32 %3, %%smid;"
                 : "=r"(r.sm0),"=l"(r.t),"=l"(r.cycle),"=r"(r.sm1) :: "memory");
    return r;
}
__device__ __forceinline__ void put_point(Q *p,u k,const Point &r,u count){
    p[2*k]=make_uint4((u)r.t,(u)(r.t>>32),(u)r.cycle,(u)(r.cycle>>32));
    p[2*k+1]=make_uint4(r.sm0,r.sm1,count,k^0xa1d5bc68u);
}
__device__ __forceinline__ void bracket(Q *p,u mode,u edge){
    // Read the two clocks on both sides before storing either sample.
    // Both predicates are grid-uniform. Only one lane per warp writes.
    if(mode&2u){
        Point x=read_point();
        if(mode&1u)__syncthreads();
        Point y=read_point();
        if(threadIdx.x%32u==0){
            u count;
            asm volatile("mov.u32 %0, %%nsmid;" : "=r"(count));
            const u k=4*((blockDim.x*blockIdx.x+threadIdx.x)/32u)+2*edge;
            put_point(p,k,x,count);
            put_point(p,k+1,y,count);
        }
    }else if(mode&1u){
        __syncthreads();
    }
}
'''+original[y:]
    kernel=replace(kernel,'__restrict__ trace)','__restrict__ trace, unsigned mode)')
    kernel=replace(kernel,'(blockDim.x!=32 && blockDim.x!=64 && blockDim.x!=128 && blockDim.x!=256)',
                   '(blockDim.x!=64 && blockDim.x!=128) || mode>3u || ((mode&2u)!=0)!=(trace!=nullptr)')
    kernel=replace(kernel,'''    if(trace){
        if(threadIdx.x==0)mark(trace,0);
        __syncthreads();
    }''','''    bracket(trace,mode,0);''')
    kernel=replace(kernel,'''    if(trace){
        __syncthreads();
        if(threadIdx.x==0)mark(trace,1);
    }''','''    bracket(trace,mode,1);''')
    need(kernel.split('    const unsigned global_thread')[1].split('    bracket(trace,mode,1)')[0]==
        original.split('    const unsigned global_thread')[1].split('    if(trace)')[0],'kernel')
    return kernel

def spec(tag):
    need(tag in LABELS,'condition')
    if tag in ('aa','q0'):return 'q0',4,510,4,0
    width=int(tag[-1])
    if tag in ('p2','d2'):return 'dynamic',1,4080,2,3 if tag=='d2' else 0
    return 'paired',1,WARPS//width,width,'ustb'.index(tag[0])
def schedule():
    rows=[]
    for i in range(2):
        for k,t in enumerate(LABELS):rows.append(['layout' if i==0 else 'warm',i,-1,k,t])
    ring=[(i+1)//2 if i%2 else -i//2 for i in range(N)]
    for cycle in range(REPS):
        groups=[]
        for pos in range(N):
            side=pos//6
            item=(pos+cycle+side)%6
            offset=(item*2+side+3*cycle)%N
            order=[LABELS[(j+offset)%N] for j in ring]
            if cycle%2:order.reverse()
            groups.append(order)
            for i,t in enumerate(order):
                rows.append(['measure',item+2,cycle,pos*N+i,t])
        need(all(set(z)==set(LABELS) for z in zip(*groups,strict=True)),'positions')
        need(Counter((x,y) for g in groups for x,y in zip(g,g[1:]))==Counter(permutations(LABELS,2)),'balance')
    for t in LABELS:
        need(Counter(i for _,i,r,j,k in rows[OFFSET:] if t==k)=={v:8 for v in range(2,8)},'input')
        key,n,g,w,m=spec(t)
        need(n*g*w==WARPS and w in WIDTHS,'size')
    need(len(rows)==600,'count')
    return rows
def protocol():
    old,_=review69.controls()
    return dict(r69=R69,ops=LOGICAL*4,words=WORDS*4,warps=WARPS,source=digest(source().encode('ascii')),
        assignments=old['assignments'],labels=LABELS,arms={t:list(spec(t)) for t in LABELS},
        schedule=schedule(),warmup=OFFSET,reps=REPS,slow_ns=THRESHOLD,screen_only=True,
        clocks=['wall_ns','event_ns','with_checks_ns'],duration=None,primary='b2 vs t2, s2 vs u2',
        comparison='paired grid, same binary, first and last bracket per warp',max_gap_ns=10**9)
def identity():
    files='scheme75.py build75.py run75.py record75.py audit75.py paired75.py'.split()
    return {f:digest((HOME/f).read_bytes()) for f in files}
if __name__=='__main__':
    p=protocol()
    print('Schedule',len(p['schedule']),digest(encoded(p)),p['source'])
