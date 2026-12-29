"""Crossed CTA geometry and anonymous per-launch time markers for four shots."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import sys

HOME=Path(__file__).resolve().parent
R67=HOME.parent/'r67' if (HOME.parent/'r67').is_dir() else HOME.parent/'grid67'
SOURCES={
 'design67.py':'0a1436817558a420e80817ce119579c8a64bb672ba7804385ae5d423561cc575',
 'form67.py':'40bc48a2179aa2304fcccb06523ed03d57804cfb335bc38338619b1722e54d7a',
 'flow67.py':'15e0408b9e46b804d4f041cb502de6c669460b5d5834c9c34b4d1ec9bfffa43f',
 'trial67.py':'a9b145ec5ab017c3a0eb54c89c8a6d1f79e76f0b4a8f5dcddf43de7e347629eb',
 'check67.py':'b1bb630650c6aa473d05c4a09ece2ef58b77d7161b6512c1ece86b7b955054f5'}
for f,h in SOURCES.items():
    path=R67/f
    if path.is_symlink() or sha256(path.read_bytes()).hexdigest()!=h:raise ValueError('R67 '+f)
sys.path.insert(0,str(R67))
import design67 as base,check67 as prior
from design67 import need,encoded,digest,replace,WORDS,LOGICAL,STRIDE,SHOTS
SIZE=(1,2,4,8)
LABELS=('q0','d2','p4','grid','p1','d8','single','p2','loop','d4','p8','d1')
N=12
OFFSET=24
THRESHOLD=127000000
def dynamic():
    code=base.programs()['q0']
    code=replace(code,'extern "C" __global__ __launch_bounds__(128)',r'''
// Instrumentation uses one thread per CTA. No identifier is assumed contiguous.
__device__ __forceinline__ void mark(Q *p,unsigned edge){
    unsigned long long now;
    unsigned sm,limit;
    asm volatile("mov.u64 %0, %%globaltimer;\n\t"
                 "mov.u32 %1, %%smid;\n\t"
                 "mov.u32 %2, %%nsmid;"
                 : "=l"(now), "=r"(sm), "=r"(limit) :: "memory");
    unsigned k=blockIdx.x*2+edge;
    p[k]=make_uint4((u)now,(u)(now>>32),sm<limit?sm:~0u,k^0x7b631927u);
}
extern "C" __global__ __launch_bounds__(256)''')
    code=replace(code,'__restrict__ out, unsigned n)','__restrict__ out, unsigned n, Q *__restrict__ trace)')
    code=replace(code,'blockDim.x!=128','(blockDim.x!=32 && blockDim.x!=64 && blockDim.x!=128 && blockDim.x!=256)')
    code=replace(code,'gridDim.x!=510','gridDim.x!=261120u/blockDim.x')
    code=replace(code,'    const int l=threadIdx.x%32, w=threadIdx.x/32,','''    if(trace){
        if(threadIdx.x==0)mark(trace,0);
        __syncthreads();
    }
    const unsigned global_thread=blockDim.x*blockIdx.x+threadIdx.x;
    const unsigned tile=global_thread/128u;
    const int l=threadIdx.x%32, w=(global_thread/32u)%4u,''')
    code=replace(code,'    panels+=blockIdx.x*3*16*32; desc+=blockIdx.x*9; out+=blockIdx.x*8192;',
        '    panels+=tile*3*16*32; desc+=tile*9; out+=tile*8192+(tile/510u)*8192u;')
    need(code.endswith('}\n'),'braces')
    return code[:-2]+'''    if(trace){
        __syncthreads();
        if(threadIdx.x==0)mark(trace,1);
    }
}
'''
def spec(label):
    if label in base.LABELS:
        fn,n,blocks,loops=base.config(label)
        return fn,n,blocks,loops,4,False
    need(label in LABELS and label[0] in 'dp','label')
    w=int(label[1])
    return 'dynamic',1,8160//w,1,w,label.startswith('d')
def positions():
    # A Williams design with twelve rotations per period, three periods.
    order=[0,1,11,2,10,3,9,4,8,5,7,6]
    rows=[]
    for j in range(2):
        for pos,k in enumerate(LABELS):rows.append(['layout' if j==0 else 'warm',j,-1,pos,k])
    for period in range(3):
        these=[]
        for bit in range(2):
            for h in (0,3,1,4,2,5):
                i=(h+period*2+bit)%6
                shift=(2*i+4*period+bit)%N
                these.append([LABELS[(i+shift)%N] for i in order])
                for pos,k in enumerate(these[-1]):
                    rows.append(['measure',2+i,period,pos+N*(len(these)-1),k])
        need(all(set(c)==set(LABELS) for c in zip(*these,strict=True)),'positions')
        pairs=Counter((x,y) for a in these for x,y in zip(a,a[1:]))
        need(len(pairs)==132 and all(x==1 for x in pairs.values()),'predecessor balance')
    for i in range(2,8):
        for k in LABELS:
            xs=[pos%N for _,j,p,pos,t in rows[OFFSET:] if j==i and k==t]
            need(len(set(xs))==len(xs)==6,'distinct positions')
    need(len(rows)==456,'schedule')
    return rows
def ownership():
    check=base.layout()
    proofs={}
    for w in SIZE:
        seen=[]
        for block in range(8160//w):
            for ix in range(w):
                tile,warp=divmod(w*block+ix,4)
                job,within=divmod(tile,510)
                out=tile*8192+job*8192
                need(out==job*STRIDE//4+within*8192 and job<4,'base address')
                seen.append([job,within,warp])
        need(seen==[[j,t,v] for j in range(4) for t in range(510) for v in range(4)],'coverage')
        proofs[str(w)]=digest(encoded(seen))
    return dict(within=check['within_tile'],warp_index=proofs)
def protocol():
    p,c,details=prior.controls()
    return dict(r67=SOURCES,prior=prior.PINS,warps=list(SIZE),labels=list(LABELS),
        image_source=digest(dynamic().encode('ascii')),assignments=ownership(),
        operations=4*LOGICAL,words=4*WORDS,schedule=positions(),timed_batches=432,
        expected_per_sm={str(w):48//w for w in SIZE},long_threshold_ns=THRESHOLD,
        repeats=3,minimum_TOPS='2311.7824',minimum_ratio='1.02244',unmarked_only=True,
        compare=['q0','single'],nominate=['p1','p2','p4','p8'],duration=False)
if __name__=='__main__':
    p=protocol()
    print('shape',digest(encoded(p)),len(p['schedule']),p['image_source'])
