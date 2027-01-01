"""Generate warp-uniform C++ CUDA for two 12-fragment layouts. No device API."""
from pathlib import Path
import sys,itertools
HERE=Path(__file__).resolve().parent
PUB=HERE if (HERE/'six_scale_h.cu').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(PUB)]
from warp12_geometry import need,ORDER,layout,inspect,digest,enc
PARENT='bc2a4efd7f0787ba62365d24b7ebe2d376ead10268c45ed7264980af2c81bda3'
SELECT=('0x7654','0x7250','0x3610')
WIDTH=(64,128)
UF=(8,16,32,64)
FORM=('row','col')
# Leftmost warp, warp count, then (panel, row, col, height, width)
# of each rectangle. z is local to this band, not the block.
def bands(kind):
    need(kind in ORDER,'mode')
    first=2040 if kind=='sum' else 1360
    panel='z/4' if kind=='sum'else'z/8*3+(z/4)%2'
    yield 0,first,[(panel,'z/2%2*3','z%2*4',3,4)]
    yield first,340,[('z/2*3+z%2','6','0',2,6)]
    if kind=='sum':
        yield 2380,340,[('z/2*3+2','6','z%2*4',2,4),('z/2*3+z%2','6','6',2,2)]
    else:
        yield 1700,340,[('z/2*3+2','z%2*4','5',4,3)]
        yield 2040,680,[('z/4*3+2','z%4*2','0',2,5),('z/4*3+z/2%2','6+z%2','6',1,2)]
def cells(boxes,order):
    need(order in FORM,'traversal')
    work=[(k,i,j)for k,(*_,h,w)in enumerate(boxes)for i in range(h)for j in range(w)]
    need(len(work)==len(set(work))==12,'12 destinations')
    if order=='col':work.sort(key=lambda ij:(ij[2],ij[1],ij[0]))
    return work
def indexing(start,boxes,mark):
    code=[f'const u z=(cta*blockDim.x+tid)/32-{start}, l=tid%32;']
    for k,(p,r,c,h,w)in enumerate(boxes):
        code.append(f'const u {mark}p{k}={p}, {mark}r{k}={r}, {mark}c{k}={c};')
    return code
def segment(start,boxes,order,dup,uf):
    work=cells(boxes,order)
    text=['float d[12][4]={};','{','const u cta=blockIdx.x, tid=threadIdx.x;']+indexing(start,boxes,'i')
    jobs=[];stores=[]
    for k,(_,_,_,h,w)in enumerate(boxes):
        text.append(f'const u s{k}=desc[ip{k}*9+8];')
        for i in range(h):
            text.extend([f'const u m{k}{i}=desc[ip{k}*9+ir{k}+{i}];',
                         f'const Q a{k}{i}=panels[ip{k}*1536+(ir{k}+{i})*32+l];'])
        for j in range(w):
            text.append(f'const Q b{k}{j}=panels[ip{k}*1536+(8+ic{k}+{j})*32+l];')
        if dup:
            for i in range(1,h):
                sc=SELECT[i-1]
                text.append(f'u dup{k}{i}; asm volatile("prmt.b32 %0,%1,%1,{sc};" : "=r"(dup{k}{i}) : "r"(s{k}));')
    for idx,(k,i,j) in enumerate(work):
        s=f'dup{k}{i}' if dup and i else f's{k}'
        jobs.append(f'    op(d[{idx}],a{k}{i},b{k}{j},m{k}{i},{s},s{k});')
        stores+=['{',f'    const u row=(or{k}+{i})*16+l/4, col=(oc{k}+{j})*8+2*(l%4);',
                 '    #pragma unroll',f'    for(u x=0;x<4;++x)out[op{k}*8192+(row+8*(x/2))*64+col+x%2]=d[{idx}][x];','}']
    text+=['if(n==1){']+jobs*2+['}else{',f'    #pragma unroll {uf}','    for(u k=0;k<65536;++k){']
    text+=['    '+s for s in jobs]+['    }','}','}']
    text+=['u cta,tid;','asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));']
    return '\n'.join('        '+s for s in text+indexing(start,boxes,'o')+stores)
def source(kind,order='row',dup=True,uf=64):
    need(kind in ORDER and order in FORM and type(dup)is bool and type(uf)is int and uf in UF,'spec')
    root=(PUB/'six_scale_h.cu').read_bytes()
    need(digest(root)==PARENT,'existing validated PTX')
    hdr=root.decode('ascii').split('    if(blockDim.x<64')[0].replace('__launch_bounds__(512)','__launch_bounds__(128)')
    lines=[hdr+'    if((blockDim.x!=64 && blockDim.x!=128) || gridDim.x>1360 || gridDim.x*blockDim.x!=87040u ||',
        '       blockDim.y!=1 || blockDim.z!=1 || gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=32768))return;',
        '    const u first=blockIdx.x*blockDim.x;']
    before=0
    for start,count,boxes in bands(kind):
        need(start==before and count%4==0,'whole block')
        before+=count
        cond=f'if(first<{before*32}u)' if before<2720 else ''
        lines+=['    '+('}else 'if start else '')+cond+'{',segment(start,boxes,order,dup,uf)]
    need(before==2720,'whole grid')
    return '\n'.join(lines+['    }','}',''])
def variants():
    return {f'{kind}_{order}_d{int(dup)}_u{uf}':(kind,order,dup,uf)
            for kind,order,dup,uf in itertools.product(ORDER,FORM,(False,True),UF)}
def check():
    # Layout fingerprints and counts must match the proven geometry.
    import json
    proof=json.loads((HERE/'warp12_geometry.json').read_bytes())
    for kind in ORDER:
        meta=inspect(kind)
        need(meta==proof['plans'][kind] and proof['proof']['minima'][kind]==meta['totals'],'geometry')
        for t in WIDTH:
            count=0
            for start,size,boxes in bands(kind):
                need(start*32%t==size*32%t==0,'one path per block')
                for w in range(start,start+size):
                    a=layout(kind,w)
                    for f in FORM:
                        alt=[a[cells(boxes,'row').index(v)]for v in cells(boxes,f)]
                        need(sorted(alt)==sorted(a),'traversal')
                    count+=1
            need(count==2720,'warp count')
    for ctl in SELECT:
        need(int(ctl,16)&0xbbbb==0x3210,'scale identity')
    fingerprints={k:digest(source(*v).encode('ascii'))for k,v in variants().items()}
    need(len(set(fingerprints.values()))==32,'sources')
    for kind in ORDER:
        path=HERE/('warp12_'+kind+'.cu')
        need(digest(path.read_bytes())==fingerprints[kind+'_col_d1_u64'],'published example')
    return digest(enc(fingerprints))
if __name__=='__main__':
    need(not sys.argv[1:],'no arguments')
    print('CPU source checks',check())
