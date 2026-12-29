"""Generate one-wave, eight-fragment sparse FP4 kernels. No GPU calls."""
from pathlib import Path
from hashlib import sha256
from itertools import product
import sys,json,os,ctypes as c,re,subprocess,tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r61').is_dir() else HERE.parent/'release'
def need(x,t):
    if not x:raise ValueError(t)
def enc(d):return json.dumps(d,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')
def digest(b):return sha256(b).hexdigest()
def pin(f,h):
    need(f.is_file() and not f.is_symlink(),'path')
    b=f.read_bytes();need(digest(b)==h,'file '+f.name)
    return b
def sealed(name,h):
    p=ROOT/name
    for ln in pin(p/'SHA256SUMS',h).decode('ascii').splitlines():
        v,k=ln.split('  ')
        need(Path(k).name==k,'path')
        pin(p/k,v)
for name,h in [('r60','aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708'),
               ('r61','1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542')]:
    sealed(name,h)
sys.path[:0]=[str(ROOT/'r61'),str(ROOT/'r60')]
import screen60
BASE=(ROOT/'r61/q0.cu').read_bytes().decode('ascii')
OP=BASE.split('__device__ __forceinline__ void qop(')[0]
WORDS=510*8192
OPS=WORDS*128*65536*2
TENSOR=510*8*8*65536
def cases():
    return [list(v) for v in product([2,4],['h','v','x'],[8,16,32,64],[0,3],['-O1','-O3'])]
def seq(rows,tour):
    cols=8//rows
    if tour=='h':
        order=[(i,j if i%2==0 else cols-1-j) for i in range(rows) for j in range(cols)]
    elif tour=='v':
        order=[(i if j%2==0 else rows-1-i,j) for j in range(cols) for i in range(rows)]
    elif tour=='x':
        order=[(j,(i+2*j)%4) for i in range(4) for j in range(2)]
        if rows==4:order=[(j,i) for i,j in order]
    else:raise ValueError('traversal')
    need(sorted(order)==list(product(range(rows),range(cols))),'bijection')
    return order
def source(case,tour_order=None):
    r,kind,u,cap,_=case;cw=8//r
    if tour_order is None:
        need(case in cases(),'case')
        route=seq(r,kind)
    else:
        need(r in (2,4) and case==[r,'path',32,3,'-O3'] and type(tour_order) in (list,tuple)
            and all(type(k) is int for k in tour_order) and sorted(tour_order)==list(range(8)),'permutation')
        route=[divmod(v,cw) for v in tour_order]
    bound='256,3' if cap else '256'
    x=OP+f"""
extern "C" __global__ __launch_bounds__({bound}) void orbit(
    const Q *__restrict__ panels,const u *__restrict__ desc,
    float *__restrict__ out,unsigned n){{
    if((blockDim.x!=64 && blockDim.x!=128 && blockDim.x!=256) ||
       blockDim.y!=1 || blockDim.z!=1 || gridDim.y!=1 || gridDim.z!=1 ||
       gridDim.x!=(130560u/blockDim.x) || (n!=1 && n!=32768))return;
    const unsigned warp=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    const unsigned w=warp&7,l=threadIdx.x&31, tile=warp>>3;
    const unsigned row=(w/{8//cw})*{r}, col=(w%{8//cw})*{cw};
    panels+=tile*3*16*32;desc+=tile*9;out+=tile*8192;
    const u sf=desc[8];
    float acc[8][4]={{}};
"""
    for i in range(r):
        x+=f'    const Q a{i}=panels[(row+{i})*32+l];\n    const u m{i}=desc[row+{i}];\n'
    for j in range(cw):
        x+=f'    const Q b{j}=panels[(8+col+{j})*32+l];\n'
    calls=''.join(f'        op(acc[{i*cw+j}],a{i},b{j},m{i},sf,sf);\n' for i,j in route)
    x+='    if(n==1){\n'+calls*2+'    }else{\n'
    x+=f'    #pragma unroll {u}\n    for(unsigned k=0;k<65536u;++k){{\n'+calls+'    }\n    }\n'
    x+=f"""    #pragma unroll
    for(unsigned j=0;j<8;++j){{
        unsigned y=16*(row+j/{cw})+l/4,x=8*(col+j%{cw})+2*(l&3);
        #pragma unroll
        for(unsigned h=0;h<4;++h)out[(y+8*(h>>1))*64+x+(h&1)]=acc[j][h];
    }}
}}
"""
    need(x.count('op(acc[')==24 and x.count('asm volatile(')==1,'program')
    return x
def decode(body):
    ops={int(k,16):s.strip() for k,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',body)}
    loops=screen60.inspect(body)
    need(len(loops)==1,'one matrix loop')
    q=loops[0]
    inst=[ops[k] for k in range(q['start'],q['end']+16,16)]
    m=[v for v in inst if v.startswith('OMMA.')]
    return dict(loop=q,uses=[sum(v.split(', ')[j].endswith('.reuse') for v in m) for j in [1,2,3,4,5]],
      local=sum('LDL.' in t or 'STL.' in t for t in ops.values()),
      movement=sum('LD' in t or 'ST' in t or t.startswith('MOV ') for t in inst),
      body=digest('\n'.join(inst).encode('ascii')),full=digest('\n'.join(ops.values()).encode('ascii')),
      others=sorted(set(x for x in inst if not x.startswith('OMMA.'))),
      count=len(ops)),inst
def build(folder,requested,routes=None):
    need(routes is None or len(routes)==len(requested),'routes')
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'isolated Windows compiler')
    folder=folder.resolve(strict=True)
    make=screen60.setup(folder)
    env=os.environ.get('PATH','')
    records=[];bins=[];assembly=[]
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)),tempfile.TemporaryDirectory(dir=HERE) as home:
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for ordinal,case in enumerate(requested):
                text=source(case,None if routes is None else routes[ordinal])
                row=dict(case=case)
                blob,log=make(lib,text,case[-1],record=row)
                for k,m in [('registers','registers'),('loads','bytes spill loads'),('stores','bytes spill stores'),('stack','bytes stack frame')]:
                    row[k]=int(re.search(r'(\d+) '+m,log)[1])
                image=Path(home)/'image.cubin';image.write_bytes(blob)
                dump=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(image)],timeout=45).decode('ascii')
                info,inst=decode(dump)
                row.update(info)
                need(digest(blob)==row['cubin_sha256'] and digest(text.encode('ascii'))==row['unit_sha256'],'binary')
                records.append(row);bins.append(blob);assembly.append(inst)
    finally:os.environ['PATH']=env
    return records,bins,assembly
def replay(folder):
    rec,_,instructions=build(folder,cases())
    expected=json.loads((HERE/'catalog82.json').read_bytes())
    need(expected==rec,'compiler changed')
    return instructions
if __name__=='__main__':
    need(len(sys.argv)==3,'mode and folder')
    if sys.argv[1]=='--offline':
        rec,_,ins=build(Path(sys.argv[2]),cases())
        print(enc(rec).decode())
    elif sys.argv[1]=='--verify':
        print('Compiler replay',len(replay(Path(sys.argv[2]))))
    else:raise ValueError('mode')
