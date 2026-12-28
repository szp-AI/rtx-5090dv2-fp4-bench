"""Three panels and 12 logical output fragments per warp. Offline generator."""
from pathlib import Path
from itertools import product
import json,hashlib,sys,ctypes as c,os,re
here=Path(__file__).resolve().parent
release=here.parent if (here.parent/'r61').is_dir() else here.parent/'release'
core=release/'r61'
def need(x,m):
    if not x:raise ValueError(m)
def digest(b):return hashlib.sha256(b).hexdigest()
def ensure(p,h):
    need(p.is_file() and not p.is_symlink() and digest(p.read_bytes())==h,'input '+p.name)
    return p.read_bytes()
def check_dependencies():
    for root,h in ((core,'1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542'),
         (release/'r60','aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708')):
        for line in ensure(root/'SHA256SUMS',h).decode('ascii').splitlines():
            value,file=line.split('  ')
            need(Path(file).name==file,'flat path')
            ensure(root/file,value)
check_dependencies()
sys.path[:0]=[str(core),str(release/'r60')]
Q=(core/'q0.cu').read_bytes().decode('ascii')
def cases():
    return [list(x) for x in product((4,8,16),('together','alternate'),('0132','0321'),(4,8,16,32))]
def order(mode,perm):
    need(mode in ('together','alternate') and perm in ('0132','0321'),'mode')
    idx=[4*p+int(h) for p in range(3) for h in perm] if mode=='together' else [4*p+int(h) for h in perm for p in range(3)]
    need(sorted(idx)==list(range(12)),'fragments')
    return idx
def code(case):
    need(case in cases(),'variant')
    w,style,perm,depth=case
    calls=[]
    for j in order(style,perm):
        p,k=divmod(j,4)
        calls.append(f'            op(d[{j}],a[{p}][{k//2}],b[{p}][{k%2}],m[{p}][{k//2}],s[{p}],s[{p}]);')
    body='\n'.join(calls)
    prefix=Q.split('__device__ __forceinline__ void qop')[0]
    return prefix+f'''
// 170 groups of three input panels. Exactly 16 warps per group.
// Every lane accumulates four words per fragment, from each of three
// otherwise unrelated panels. One round is two ordered K128 steps.
extern "C" __global__ __launch_bounds__({32*w},{16//w}) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){{
    if(blockDim.x!={w*32} || blockDim.y!=1 || blockDim.z!=1 ||
       gridDim.x!={2720//w} || gridDim.y!=1 || gridDim.z!=1 ||
       (n!=1 && n!=32768))return;
    const int wi=blockIdx.x*{w}+threadIdx.x/32;
    const int group=wi/16, t=wi%16, lane=threadIdx.x%32;
    const int row=(t/4)*2,col=(t%4)*2;
    Q a[3][2],b[3][2];
    u m[3][2],s[3];
    #pragma unroll
    for(int p=0;p<3;++p){{
        const int tile=group*3+p;
        s[p]=desc[9*tile+8];
        #pragma unroll
        for(int j=0;j<2;++j){{
            a[p][j]=panels[(48*tile+row+j)*32+lane];
            b[p][j]=panels[(48*tile+8+col+j)*32+lane];
            m[p][j]=desc[9*tile+row+j];
        }}
    }}
    float d[12][4]={{}};
    if(n==1){{
{body}
{body}
    }}else{{
        #pragma unroll {depth}
        for(unsigned k=0;k<65536u;++k){{
{body}
        }}
    }}
    #pragma unroll
    for(int j=0;j<12;++j){{
        const int tile=group*3+j/4,g=j%4;
        const int r=(row+g/2)*16+lane/4,c0=(col+g%2)*8+(lane%4)*2;
        #pragma unroll
        for(int h=0;h<4;++h)
            out[tile*8192+(r+8*(h/2))*64+c0+(h%2)]=d[j][h];
    }}
}}
'''
def compile_set(folder,subset=None,detail=True):
    import screen60
    target=cases() if subset is None else subset
    need(target and all(q in cases() or q==['q0'] for q in target),'selection')
    build=screen60.setup(folder)
    save=os.environ.get('PATH','')
    result=[];images=[]
    try:
        os.environ['PATH']=str(folder)+os.pathsep+save
        with os.add_dll_directory(str(folder)):
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for case in target:
                src=code(case) if case!=['q0'] else Q
                if detail:out=screen60.compile_one(build,lib,folder,src,'-O3')
                else:
                    out={}
                    binary,log=build(lib,src,'-O3',record=out)
                    out['registers']=int(re.search(r'(\d+) registers',log)[1])
                    for key,term in [('stores','spill stores'),('loads','spill loads'),('stack','stack frame')]:
                        out[key]=int(re.search(r'(\d+) bytes '+term,log)[1])
                    images.append(binary)
                result.append(dict(case=case,**out))
    finally:os.environ['PATH']=save
    return result,images
def canonical(d):return json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==2,'python -I -B triple.py NVRTC_DIR')
    data,_=compile_set(Path(sys.argv[1]).resolve())
    file=here/'compilations.json'
    if not file.exists() and here.name=='triplet':
        with file.open('xb') as f:f.write(canonical(data))
    need(file.read_bytes()==canonical(data),'compilation replay')
    print('No GPU launch.',len(data),'cases;',sum(not any(q[k] for k in ['stores','loads','stack']) for q in data),'without stack or spills.')
