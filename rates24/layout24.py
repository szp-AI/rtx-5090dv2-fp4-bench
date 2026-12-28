"""Eight warps per three panels. CUDA source and exact address checks only."""
from hashlib import sha256
import itertools
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
FAMILIES=('split','even')
ORDER=('row','snake','weave')
SHAPES=((680,64),(340,128),(170,256))
OPS=70_093_866_270_720
WORDS=4_177_920
Q0='3966b6d90dfb73cfc9e13bb72b591bf194e87da048c22e621e614cb7be2fecf3'


def need(ok,why):
    if not ok:
        raise ValueError(why)


def cases():
    return list(itertools.product(FAMILIES,ORDER,(4,8,16,32)))


def route(kind,w,j):
    need(kind in FAMILIES and 0<=w<8 and 0<=j<24,'fragment')
    if kind=='split' and j<16:
        return (w//4,4*((w//2)%2)+j//4,4*(w%2)+j%4)
    return (j//8,2*(w//2)+(j%8)//4,4*(w%2)+j%4)


def order(style):
    if style=='row':
        return list(range(24))
    if style=='snake':
        return [j if j//4%2==0 else j^3 for j in range(24)]
    need(style=='weave','order')
    return [8*p+k for k in range(8) for p in range(3)]


def addresses():
    result={}
    for kind in FAMILIES:
        maps=[]
        totals=[0]*4
        reached=bytearray(3*8192)
        for w in range(8):
            current=[route(kind,w,j) for j in range(24)]
            maps.extend(current)
            a=len({(p,r) for p,r,c in current})
            b=len({(p,c) for p,r,c in current})
            s=len({p for p,r,c in current})
            totals=[x+y for x,y in zip(totals,(a,b,a,s))]
            for panel,r,c in current:
                for lane in range(32):
                    for h in range(4):
                        q=panel*8192+(16*r+lane//4+8*(h//2))*64+8*c+2*(lane%4)+h%2
                        need(0<=q<len(reached) and not reached[q],'duplicate output')
                        reached[q]=1
        need(all(reached) and len(reached)*170==WORDS,'coverage')
        result[kind]=[WORDS,*totals]
        yield kind,maps,result[kind]


def check():
    routes={}
    result={}
    for k,m,r in addresses():
        routes[k]=m
        result[k]=r
    for blocks,nt in SHAPES:
        ids=[(cta*nt+t)//32 for cta in range(blocks) for t in range(0,nt,32)]
        need(ids==list(range(1360)),'flat warp order')
    need(1360*24*65536*32768==WORDS*2*128*65536==OPS,'equivalent work')
    need(all(sorted(order(style))==list(range(24)) for style in ORDER),'permutation')
    other=json.loads(subprocess.check_output(['node',HERE/'route_check.cjs'],
                       input=json.dumps(dict(routes=routes)).encode(),timeout=45))
    need(result==other,'reverse address check')
    return result


def prefix(root):
    raw=(root/'r61/q0.cu').read_bytes()
    need(sha256(raw).hexdigest()==Q0,'expected original K128 operation')
    return raw.decode('ascii').split('__device__ __forceinline__ void qop')[0]


def source(head,kind,style,depth):
    need((kind,style,depth) in cases(),'candidate')
    # Each panel owns its scale and metadata. Share an operand only within a panel.
    groups=([(0,4,'w/4','4*((w/2)%2)'),(16,2,'2','2*(w/2)')] if kind=='split'
            else [(8*i,2,str(i),'2*(w/2)') for i in range(3)])
    lines=[]
    calls=[]
    stores=[]
    for part,(base,height,panel,row) in enumerate(groups):
        lines.append(f'    const u t{part}=first+{panel}, r{part}={row}, s{part}=desc[9*t{part}+8];')
        for x in range(height):
            lines.append(f'    const Q a{part}_{x}=panels[(48*t{part}+r{part}+{x})*32+lane];')
            lines.append(f'    const u m{part}_{x}=desc[9*t{part}+r{part}+{x}];')
        for y in range(4):
            lines.append(f'    const Q b{part}_{y}=panels[(48*t{part}+8+col+{y})*32+lane];')
        for x in range(height):
            for y in range(4):
                j=base+4*x+y
                need(j==len(calls),'emission order')
                calls.append(f'        op(d[{j}],a{part}_{x},b{part}_{y},m{part}_{x},s{part},s{part});')
                stores.append(f'    store(out,t{part},r{part}+{x},col+{y},lane,d[{j}]);')
    body='\n'.join(calls[j] for j in order(style))
    loads='\n'.join(lines)
    tail='\n'.join(stores)
    return head+f'''
__device__ __forceinline__ void store(float *out,u tile,u row,u col,u lane,const float *d){{
    const u r=16*row+lane/4, c=8*col+2*(lane%4);
    #pragma unroll
    for(int h=0;h<4;++h)out[tile*8192+(r+8*(h/2))*64+c+h%2]=d[h];
}}
// The three accepted shapes enumerate the same 1,360 flat warps.
extern "C" __global__ __launch_bounds__(256) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){{
    if(blockDim.y!=1 || blockDim.z!=1 || gridDim.y!=1 || gridDim.z!=1 ||
       !((blockDim.x==64 && gridDim.x==680) || (blockDim.x==128 && gridDim.x==340) ||
         (blockDim.x==256 && gridDim.x==170)) || (n!=1 && n!=32768))return;
    const u wi=(blockIdx.x*blockDim.x+threadIdx.x)/32;
    const u w=wi%8, lane=threadIdx.x%32, first=3*(wi/8), col=4*(w%2);
{loads}
    float d[24][4]={{}};
    if(n==1){{
{body}
{body}
    }}else{{
        #pragma unroll {depth}
        for(unsigned k=0;k<65536u;++k){{
{body}
        }}
    }}
{tail}
}}
'''


if __name__=='__main__':
    print(json.dumps(check()))
