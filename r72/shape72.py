"""Partition exactly 2,040 warps among CTA sizes dividing 12. One output per location."""
from pathlib import Path
from collections import Counter
from itertools import permutations
from hashlib import sha256
import json,sys
HERE=Path(__file__).resolve().parent
BASE=HERE.parent if (HERE.parent/'r67').is_dir() else HERE.parent/'release'
def need(ok,m):
    if not ok:raise ValueError(m)
def sha(b):return sha256(b).hexdigest()
def pin(f,h):
    b=f.read_bytes()
    need(not f.is_symlink() and sha(b)==h,'dependency '+f.name)
    return b
def enc(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
bindings={'r65':'d6b08612aa6c132d644aeee5bf79e39423edcdbbf25276089f817708991f3fb9',
    'r67':'5fb222a63402d087b445e56a6d3253933eebd881bb6b2728337d698284a2c88f'}
for q,h in bindings.items():
    root=BASE/q
    for l in pin(root/'SHA256SUMS',h).decode('ascii').splitlines():
        digest,k=l.split('  ')
        need(k==Path(k).name,'path')
        pin(root/k,digest)
for k,h in [('image69.py','d6c3dab1d5dcbad60e1ec5947ad5ad28c9fe79ec510105a12482dff3fe4d3298'),
            ('shapes69.py','facbd28fdab7439e005bb625d18e8e465810c99e9da5d863933558495b04f7e4')]:pin(BASE/'r69'/k,h)
sys.path[:0]=[str(BASE/k) for k in ('r69','r67','r65','r61','r64')]
import shapes69 as prior,design as d
from design67 import replace
pin(BASE/'r64/power_interval.py','194d398170336292bae73f7e7b29e56d32fc6be0e77d3cc31d678f1f00f6c7e5')
K=(1,2,3,4,6,12)
labels=['q0','m3','p4','p1','m2','m12','p6','m1','fused','m4','p3','p12','m6','p2']
N=len(labels)
TOTAL=2040
OPS=d.OPS
WORDS=d.WORDS
def parse(tag):
    need(tag in labels,'tag')
    w=4 if tag=='q0' else 12 if tag=='fused' else int(tag[1:])
    return (tag if tag in ('q0','fused') else 'flex'),w,TOTAL//w,tag.startswith('m')
def unit(fused):
    code=prior.base.programs()['q0']
    code=replace(code,'__launch_bounds__(128)','__launch_bounds__(384)')
    body=code.split('    Q a[3][4]')[1]
    if fused:
        code=replace(code,'blockDim.x!=128','blockDim.x!=384')
        code=replace(code,'gridDim.x!=510','gridDim.x!=170')
        code=replace(code,'    const int l=threadIdx.x%32, w=threadIdx.x/32,','''    const unsigned tile=blockIdx.x*3u+threadIdx.x/128u;
    const int l=threadIdx.x%32, w=(threadIdx.x/32)%4,''')
    else:
        code=replace(code,'extern "C" __global__ __launch_bounds__(384)',r'''
// Record timer and cycle samples next to one another, between two local SM reads.
// Aggregate by count only on the host. Device timestamps never leave the process.
__device__ __forceinline__ void stamp(Q *p, u end) {
    u sm0,sm1,count;
    unsigned long long t,c;
    asm volatile("mov.u32 %0, %%smid;\n\t"
                 "mov.u64 %1, %%globaltimer;\n\t"
                 "mov.u64 %2, %%clock64;\n\t"
                 "mov.u32 %3, %%smid;\n\t"
                 "mov.u32 %4, %%nsmid;"
                 : "=r"(sm0),"=l"(t),"=l"(c),"=r"(sm1),"=r"(count) :: "memory");
    const u k=blockIdx.x*2u+end;
    p[2*k]=make_uint4((u)t,(u)(t>>32),(u)c,(u)(c>>32));
    p[2*k+1]=make_uint4(sm0,sm1,count,k^0x6d3c2da7u);
}
extern "C" __global__ __launch_bounds__(384)''')
        code=replace(code,'__restrict__ out, unsigned n)','__restrict__ out, unsigned n, Q *__restrict__ marks)')
        code=replace(code,'blockDim.x!=128','('+' && '.join('blockDim.x!='+str(32*w) for w in K)+')')
        code=replace(code,'gridDim.x!=510','gridDim.x!=65280u/blockDim.x')
        code=replace(code,'    const int l=threadIdx.x%32, w=threadIdx.x/32,','''    if(marks){
        if(threadIdx.x==0)stamp(marks,0);
        __syncthreads();
    }
    const unsigned pos=blockIdx.x*blockDim.x+threadIdx.x, tile=pos/128u;
    const int l=threadIdx.x%32, w=(pos/32u)%4u,''')
    code=replace(code,'    panels+=blockIdx.x*3*16*32; desc+=blockIdx.x*9; out+=blockIdx.x*8192;',
                      '    panels+=tile*3*16*32; desc+=tile*9; out+=tile*8192;')
    need(code.split('    Q a[3][4]')[1]==body and code.endswith('}\n'),'matrix body')
    if not fused:
        code=code[:-2]+'''    if(marks){
        __syncthreads();
        if(threadIdx.x==0)stamp(marks,1);
    }
}
'''
    return code
def ownership():
    columns=[]
    for arm in labels:
        fn,w,blocks,_=parse(arm)
        need(blocks%170==0 and blocks*w==TOTAL and blocks*w*32==510*128,'shape')
        locations=[]
        for b in range(blocks):
            for j in range(w):
                if fn=='fused':tile,warp=3*b+j//4,j%4
                elif fn=='q0':tile,warp=b,j
                else:tile,warp=divmod(b*w+j,4)
                locations.append([tile,warp])
        need(locations==[[t,j] for t in range(510) for j in range(4)],'assignment')
        columns.append(sha(enc(locations)))
    need(len(set(columns))==1,'map')
    return columns[0]
def schedule():
    # 42 sets of 14 all-different conditions, 7 sets per input.
    seq=[(j+1)//2 if j%2 else -(j//2) for j in range(N)]
    rows=[]
    for cycle in range(3):
        groups=[]
        for j in range(N):
            offset=(j*5+cycle*3)%N
            idx=3+(cycle*N+j)%6
            ring=[labels[(k+offset)%N] for k in seq]
            if cycle==1:ring.reverse()
            groups.append(ring)
            for a,tag in enumerate(ring):rows.append([cycle,j,idx,a,tag])
        need(all(set(t)==set(labels) for t in zip(*groups,strict=True)),'positions')
        need(Counter((x,y) for a in groups for x,y in zip(a,a[1:]))==Counter(permutations(labels,2)),'order')
    need(len(rows)==588 and all(Counter(i for c,j,i,a,t in rows if t==tag)=={i:7 for i in range(3,9)}
                                for tag in labels),'input')
    return rows
def schema():
    db=d.schema()
    return dict(ops=OPS,words=WORDS,q0=db['arms']['q0'],data=db['data'],sizes=list(K),
        controls=bindings,order=schedule(),assignment=ownership(),
        programs={k:sha(unit(k=='fused').encode('ascii')) for k in ('fused','flex')},
        rules=dict(required_TOPS='2311.7824',relative='1.02244',unmarked_only=True,
            per_round=True,clocks=['wall','event'],input_wins=5,omit_one=True),
        marker='SM-GlobalTimer-clock64-SM pair',continuous=False)
if __name__=='__main__':
    info=schema()
    print('Grouped output',sha(enc(info)),len(info['order']))
