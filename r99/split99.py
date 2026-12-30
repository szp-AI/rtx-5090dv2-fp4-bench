"""Warp-local reduction of independent partial accumulators for K128.
Each update remains a real sparse FP4 MMA. The reduction earns no work credit.
"""
from pathlib import Path
from itertools import product
import sys,os,json,re,gzip,ctypes as ct,tempfile,subprocess,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r82').is_dir() else HERE.parent/'release'
def need(c,why):
    if not c:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(q):return json.dumps(q,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
def pin(p,h):
    need(p.is_file() and not p.is_symlink(),'path')
    b=p.read_bytes();need(sha(b)==h,'pinned '+p.name)
    return b
for line in pin(ROOT/'r82/SHA256SUMS','9811f531c3bcf55bcc598275cff0cb149de147f17198dfa851412577a1677c3f').decode('ascii').splitlines():
    v,k=line.split('  ')
    need(Path(k).name==k,'entry');pin(ROOT/'r82'/k,v)
sys.path.insert(0,str(ROOT/'r82'))
import tile82 as ref
WORDS=4177920
STEPS=65536
MMA=2139095040
OPS=MMA*32768
SHAPES=[[1,1],[1,2],[2,1],[2,2],[1,4],[4,1],[2,4],[4,2],[4,4]]
def cases():
    answer=[]
    for r,c in SHAPES:
        f=r*c
        for chains in (4,8,16,32):
            if chains<f:continue
            s=chains//f
            for tour in (['linear','group'] if s>1 and f>1 else ['linear']):
                for length,opt in product([64,128,256],['-O1','-O3']):
                    answer.append([r,c,s,tour,length,opt])
    need(len({tuple(z) for z in answer})==len(answer),'duplicate')
    return answer
def arrange(r,c,s,tour):
    pairs=[(i,j,b) for i,j,b in product(range(r),range(c),range(s))]
    if tour=='linear':pairs.sort(key=lambda t:(t[2],t[0],t[1]))
    else:need(tour=='group','tour')
    return pairs
def reductions(s):
    n=1
    while n<s:
        for i in range(0,s,2*n):yield i,i+n
        n*=2
def source(case,marked=False):
    need(case in cases(),'case')
    r,c,s,tour,length,opt=case
    f=r*c;size=f*s;lanes=64//f
    x=ref.OP+"""
__device__ __forceinline__ float merge(float x,float y) {
    float z;
    asm volatile("add.rn.f32 %0,%1,%2;" : "=f"(z) : "f"(x),"f"(y));
    return z;
}
"""
    x+=f"""
extern "C" __global__ __launch_bounds__(256) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){{
    if((blockDim.x!=64 && blockDim.x!=128 && blockDim.x!=256) ||
       blockDim.y!=1 || blockDim.z!=1 || gridDim.y!=1 || gridDim.z!=1 ||
       gridDim.x!=({510*lanes*32}u/blockDim.x) || (n!=1 && n!=32768))return;
    const unsigned warp=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    const unsigned w=warp%{lanes},l=threadIdx.x&31,tile=warp/{lanes};
    const unsigned row=(w/{8//c})*{r},col=(w%{8//c})*{c};
    panels+=tile*3*16*32;desc+=tile*9;out+=tile*8192;
    const u sf=desc[8];
    float acc[{size}][4]={{}};
"""
    if marked:
        allow=(32770 if s>16 else 32769)
        x=x.replace('(n!=1 && n!=32768)',f'(n!=1 && (n<32768u || n>{allow}u))')
    for i in range(r):
        x+=f'    const Q a{i}=panels[(row+{i})*32+l];\n    const u m{i}=desc[row+{i}];\n'
    for i in range(c):
        x+=f'    const Q b{i}=panels[(8+col+{i})*32+l];\n'
    def call(i,j,b):
        return f'        op(acc[{f*b+c*i+j}],a{i},b{j},m{i},sf,sf);\n'
    x+='    if(n==1){\n'
    x+=''.join(call(i,j,0 if marked else h%s) for h,i,j in product(range(2),range(r),range(c)))
    x+='    }else{\n'
    if marked:
        for b in range(s):
            x+=f'    const float z{b}=(n=={32769+b//16}u)?{1<<((b%16)+(b//16))}.0f:0.0f;\n'
            x+=f'    #pragma unroll\n    for(unsigned j={b*f};j<{(b+1)*f};++j){{\n        #pragma unroll\n        for(unsigned h=0;h<4;++h)acc[j][h]=z{b};\n    }}\n'
    x+=f'    #pragma unroll {length//size}\n    for(unsigned z=0;z<{STEPS//s}u;++z){{\n'
    x+=''.join(call(*v) for v in arrange(r,c,s,tour))+'    }\n    }\n'
    for left,right in reductions(s):
        for j in range(f):
            x+=f'    #pragma unroll\n    for(unsigned h=0;h<4;++h)acc[{left*f+j}][h]=merge(acc[{left*f+j}][h],acc[{right*f+j}][h]);\n'
    x+=f"""    #pragma unroll
    for(unsigned j=0;j<{f};++j){{
        unsigned y=16*(row+j/{c})+l/4,x=8*(col+j%{c})+2*(l&3);
        #pragma unroll
        for(unsigned h=0;h<4;++h)out[(y+8*(h>>1))*64+x+(h&1)]=acc[j][h];
    }}
}}
"""
    need(x.count('op(acc[')==2*f+size and x.count('=merge(')==f*(s-1),'source')
    return x

def asm(sass):
    table={int(k,16):s.strip() for k,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',sass)}
    need(list(table)==list(range(0,16*len(table),16)),'instructions')
    return list(table.values())
def build(folder,requested,marked=False):
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'compiler host')
    folder=folder.resolve(strict=True)
    make=ref.screen60.setup(folder)
    env=os.environ.get('PATH','');results=[];bins=[];raw=[]
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)),tempfile.TemporaryDirectory(dir=HERE) as home:
            lib=ct.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for case in requested:
                text=source(case,marked)
                r=dict(case=case)
                blob,log=make(lib,text,case[-1],record=r)
                for k,m in [('registers','registers'),('loads','bytes spill loads'),('stores','bytes spill stores'),('stack','bytes stack frame')]:
                    r[k]=int(re.search(r'(\d+) '+m,log)[1])
                p=Path(home)/'sample.cubin';p.write_bytes(blob)
                dump=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(p)],timeout=40).decode('ascii')
                need(r['unit_sha256']==sha(text.encode('ascii')) and r['cubin_sha256']==sha(blob),'digest')
                full=asm(dump);loops=ref.screen60.inspect(dump)
                need(len(loops)==1,'loop count')
                q=loops[0];body=full[q['start']//16:q['end']//16+1]
                r.update(loop=q,instructions=len(full),body=sha(enc(body)),assembly=sha(enc(full)),
                   local=sum('LDL.' in t or 'STL.' in t for t in full),
                   fadds=sum(t.startswith('FADD') for t in full),
                   static_mma=sum('OMMA.' in t for t in full))
                results.append(r);bins.append(blob);raw.append(full)
    finally:os.environ['PATH']=env
    return results,bins,raw
