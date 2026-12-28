"""One warp owns a 4x4 plus either 2x4 or 4x2 sparse FP4 tile in another panel.
This module generates CUDA C++ and inspects the compiled code. No driver calls.
"""
from pathlib import Path
from itertools import product
import json,hashlib,sys,ctypes as c,os,re,tempfile,subprocess
here=Path(__file__).resolve().parent
release=here.parent if (here.parent/'r62').is_dir() else here.parent/'release'
def need(x,m):
    if not x:raise ValueError(m)
def digest(b):return hashlib.sha256(b).hexdigest()
def canonical(d):return json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def ensure(p,h):
    need(p.is_file() and not p.is_symlink() and digest(p.read_bytes())==h,'input '+p.name)
    return p.read_bytes()
def check_dependencies():
    for sub,h in [('r61','1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542'),
                  ('r60','aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708'),
                  ('r62','1491193969d6103672e55745881abdb60cb178e24a163955326f2cf6002157f7')]:
        root=release/sub
        for line in ensure(root/'SHA256SUMS',h).decode('ascii').splitlines():
            value,file=line.split('  ')
            need(Path(file).name==file,'flat path')
            ensure(root/file,value)
check_dependencies()
sys.path[:0]=[str(release/k) for k in ['r61','r60','r62']]
Q=(release/'r61/q0.cu').read_text('ascii')
def cases():
    return [list(x) for x in product((2,4,8),('h','v'),('rows','cols','braid','repeat'),(4,8,16))]
def extra():
    return [[8,h,order,u,opt] for h,order,u,opt in product(('h','v'),('rows','cols','braid','repeat'),
          (8,16,32),('-O1','-O2','-O3')) if opt!='-O3' or u==32]
def shape(tile):
    need(tile in ('h','v'),'residual')
    return (2,4) if tile=='h' else (4,2)
def order(style,h,w):
    def walk(x,y):
        if style=='cols':return [j*y+i for i in range(y) for j in (range(x) if i%2==0 else reversed(range(x)))]
        if style=='repeat':return [j*y+i for j in range(x) for i in range(y)]
        return [j*y+i for j in range(x) for i in (range(y) if j%2==0 else reversed(range(y)))]
    a=walk(4,4);b=[16+x for x in walk(h,w)]
    if style=='braid':v=[p for j in range(8) for p in [a[j*2],a[j*2+1],b[j]]]
    else:v=a+b
    need(sorted(v)==list(range(24)),'permutation')
    return v
def code(case):
    need(case in cases() or case in extra(),'variant')
    n,tail,style,unroll=case[:4]
    h,w=shape(tail)
    calls=[]
    for j in order(style,h,w):
        if j<16:x,y=divmod(j,4);kind=0
        else:x,y=divmod(j-16,w);kind=1
        calls.append(f'            op(d[{j}],a{kind}[{x}],b{kind}[{y}],m{kind}[{x}],s{kind},s{kind});')
    body='\n'.join(calls)
    prefix=Q.split('__device__ __forceinline__ void qop')[0]
    return prefix+f'''
// 170 groups. Within each group, warps 0..3 cover the first panel,
// warps 4..7 the second, and all eight also split the third panel.
extern "C" __global__ __launch_bounds__({32*n},{8//n}) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){{
    if(blockDim.x!={32*n} || blockDim.y!=1 || blockDim.z!=1 ||
       gridDim.x!={1360//n} || gridDim.y!=1 || gridDim.z!=1 ||
       (n!=1 && n!=32768))return;
    const int wi=blockIdx.x*{n}+threadIdx.x/32;
    const int group=wi/8,t=wi%8,l=threadIdx.x%32;
    const int p0=group*3+t/4,p1=group*3+2;
    const int r0=(t%4/2)*4,c0=(t%2)*4;
    const int r1=(t/{8//w})*{h},c1=(t%{8//w})*{w};
    Q a0[4],b0[4],a1[{h}],b1[{w}];
    u m0[4],m1[{h}],s0=desc[p0*9+8],s1=desc[p1*9+8];
    #pragma unroll
    for(int j=0;j<4;++j){{
        a0[j]=panels[(48*p0+r0+j)*32+l];
        b0[j]=panels[(48*p0+8+c0+j)*32+l];
        m0[j]=desc[p0*9+r0+j];
    }}
    #pragma unroll
    for(int j=0;j<{h};++j){{
        a1[j]=panels[(48*p1+r1+j)*32+l];
        m1[j]=desc[p1*9+r1+j];
    }}
    #pragma unroll
    for(int j=0;j<{w};++j)b1[j]=panels[(48*p1+8+c1+j)*32+l];
    float d[24][4]={{}};
    if(n==1){{
{body}
{body}
    }}else{{
        #pragma unroll {unroll}
        for(unsigned k=0;k<65536u;++k){{
{body}
        }}
    }}
    #pragma unroll
    for(int j=0;j<24;++j){{
        const int row=j<16?r0+j/4:r1+(j-16)/{w};
        const int col=j<16?c0+j%4:c1+(j-16)%{w};
        const int pm=j<16?p0:p1;
        #pragma unroll
        for(int v=0;v<4;++v){{
            int r=16*row+l/4+8*(v/2);
            int c=8*col+2*(l%4)+v%2;
            out[pm*8192+r*64+c]=d[j][v];
        }}
    }}
}}
'''
def decode(dump):
    import screen60
    ops={int(k,16):s.strip() for k,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',dump)}
    loops=screen60.inspect(dump)
    need(len(loops)>=1,'matrix loop')
    a,b=loops[0]['start'],loops[0]['end']
    main=[s for i,s in ops.items() if a<=i<=b]
    OM=[s for s in main if s.startswith('OMMA.')]
    uses=[sum(v.split(', ')[i].endswith('.reuse') for v in OM) for i in (1,2,3,4,5)]
    report=dict(loops=loops,reuse=uses,loads_main=sum('LD' in x for x in main),
       local=sum('LDL.' in x or 'STL.' in x for x in ops.values()),
       moves=sum(x.startswith('MOV ') for x in main),body=digest('\n'.join(main).encode('ascii')),
       stores_out=sum('STG.' in x for x in ops.values()),instruction_count=len(ops))
    return report,ops
def compile_set(folder,subset=None,inspect=True):
    import screen60
    selection=cases() if subset is None else subset
    need(selection and all(q in cases() or q in extra() or q==['q0'] for q in selection),'variants')
    build=screen60.setup(folder)
    env=os.environ.get('PATH','')
    records=[];bins=[];assembly=[]
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)),tempfile.TemporaryDirectory(dir=here) as d:
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for case in selection:
                src=Q if case==['q0'] else code(case)
                row=dict(case=case)
                blob,log=build(lib,src,case[4] if len(case)==5 else '-O3',record=row)
                for key,label in [('registers','registers'),('loads','bytes spill loads'),('stores','bytes spill stores'),('stack','bytes stack frame')]:
                    row[key]=int(re.search(r'(\d+) '+label,log)[1])
                if inspect:
                    image=Path(d)/'inspect.cubin';image.write_bytes(blob)
                    dump=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(image)],timeout=45).decode('ascii')
                    note,ops=decode(dump)
                    row.update(note);assembly.append(ops)
                records.append(row)
                bins.append(blob)
    finally:os.environ['PATH']=env
    return records,bins,assembly
def save(records,name):
    doc=canonical(records)
    output=here/name
    if not output.exists() and here.name=='wide':
        with output.open('xb') as f:f.write(doc)
    need(output.read_bytes()==doc,'verification')
    print('Offline.',len(records),'images',sum(r['stack']==r['loads']==r['stores']==0 for r in records),'clean.')
def main():
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==2,'python -I -B wide.py NVRTC_DIR')
    folder=Path(sys.argv[1]).resolve(strict=True)
    records,bins,ops=compile_set(folder,[['q0']]+cases())
    save(records,'binaries.json')
    save(compile_set(folder,extra())[0],'extended.json')
if __name__=='__main__':main()
