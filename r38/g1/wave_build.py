"""Sparse FP4 wave-size, independent-accumulator and warp ownership experiment.
Generate CUDA and compile for SM120a. No device execution in this module.
"""
from k780_build36 import *
from build_or4 import TAG,or4_compile
from collections import OrderedDict

GRID=2040
ROUNDS=8192
WORK=q.totals('q0',N)['ops']
# R,C tiles per warp, warps per CTA, K64 assignment, optimization
CONFIG={
 'O16':(4,4,4,'O','-O3'),
 'Or16':(4,4,4,'O','-O1'),
 'O8r':(4,2,8,'O','-O1'),
 'O8c':(2,4,8,'O','-O1'),
 'O4':(2,2,4,'O','-O1'),
 'O2':(1,2,4,'O','-O1'),
 'Q16':(4,4,4,'Q','-O3'),
 'Q8':(4,2,8,'Q','-O1'),
 'Q4':(2,2,4,'Q','-O1'),
 'M16b4':(4,4,4,'b4','-O1'),
 'M8w4':(4,2,8,'w4','-O1'),
 'M8w8':(4,2,8,'w8','-O1'),
 'M4b8':(2,2,4,'b8','-O1')}
def ownership(mode,cta,w):
    if mode in ('Q','O'):return mode=='Q'
    return (cta if mode[0]=='b' else w)%int(mode[1:])==0

def geometry(label):
    R,C,W,mode,opt=CONFIG[label]
    parts=64//(R*C*W)
    check(parts*R*C*W==64 and parts>0,'tile')
    grid=GRID*parts
    qwarps=sum(ownership(mode,i,w) for i in range(grid) for w in range(W))
    o=(grid*W-qwarps)*R*C*ROUNDS*2
    qn=qwarps*R*C*ROUNDS*4
    check(o*32768+qn*16384==WORK,'logical operations')
    seen=np.zeros((128,64),'u1')
    for part in range(parts):
        for w in range(W):
            rw,cw=divmod(part*W+w,8//C)
            for j in range(R*C):
                for l in range(32):
                    r=16*(rw*R+j//C)+l//4
                    col=8*(cw*C+j%C)+2*(l%4)
                    for h in range(4):seen[r+8*(h//2),col+h%2]+=1
    check((seen==1).all(),'unique stores')
    return dict(grid=grid,words=GRID*8192,omma=o,qmma=qn,ops=WORK,nt=W*32,
                tag=label,mode=mode,rounds=ROUNDS,tiles=[R,C],parts=parts)

def source(label):
    R,C,W,mode,opt=CONFIG[label]
    g=geometry(label)
    q0=(S/'cu'/'q0.cu').read_text(encoding='ascii')
    src=q0.split('// Compile-only')[0]
    if label in ['O16','Or16','Q16']:
        p={'O16':S/'cu'/'q0.cu','Q16':S/'cu'/'q16.cu','Or16':BASE/(TAG+'.cu')}[label]
        base=p.read_text(encoding='ascii')
        check(base.count('gridDim.x!=510')==1 and base.count('n!=16384 && n!=32768')==1,'base source')
        return base.replace('gridDim.x!=510','gridDim.x!=2040').replace('n!=16384 && n!=32768','n!=8192')
    src+=f"""
// Each tile contains 8x8 m16n8 output fragments. All warps in the CTA
// read a single panel, and each warp owns a disjoint rectangle.
extern "C" __global__ __launch_bounds__({W*32}) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){{
    if(blockDim.x!={W*32} || blockDim.y!=1 || blockDim.z!=1 ||
       gridDim.x!={g['grid']} || gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=8192))return;
    const int tile=blockIdx.x/{g['parts']}, w=threadIdx.x/32, l=threadIdx.x%32;
    const int wi=(blockIdx.x%{g['parts']})*{W}+w;
    const int row=(wi/{8//C})*{R}, col=(wi%{8//C})*{C};
    panels+=tile*3*16*32; desc+=tile*9; out+=tile*8192;
    const u s=desc[8];
    float acc[{R*C}][4]={{}};
"""
    def body(useq):
        planes=[1,2] if useq else [0]
        b=''
        for i in range(R): b+=f'        u m{i}=desc[row+{i}];\n'
        for p in planes:
            for i in range(R): b+=f'        Q a{p}_{i}=panels[({p}*16+row+{i})*32+l];\n'
            for j in range(C): b+=f'        Q b{p}_{j}=panels[({p}*16+8+col+{j})*32+l];\n'
        unroll=128//(R*C*len(planes))
        b+=f'        #pragma unroll {unroll}\n        for(unsigned k=0;k<2u*n;k++){{\n'
        for p in planes:
            for j in range(C):
                for i in range(R):
                    b+=f'            {"qop" if useq else "op"}(acc[{i*C+j}],a{p}_{i},b{p}_{j},m{i},s,s);\n'
        return b+'        }\n'
    if mode in ['O','Q']:src+=body(mode=='Q')
    else:
        key='blockIdx.x' if mode[0]=='b' else 'w'
        src+=f'    if(({key}%{mode[1:]})==0){{\n'+body(True)+'    }else{\n'+body(False)+'    }\n'
    src+=f"""
    #pragma unroll
    for(int j=0;j<{R*C};j++){{
        int r=16*(row+j/{C})+l/4,c=8*(col+j%{C})+2*(l%4);
        #pragma unroll
        for(int h=0;h<4;h++)out[(r+8*(h/2))*64+c+h%2]=acc[j][h];
    }}
}}
"""
    return src

def build(a,include_controls=True):
    binding()
    images={}
    if include_controls:
        images=compile36(a)
        images[TAG]=or4_compile(a)[TAG]
        for key,(_,m) in images.items():
            m['layout']=dict(grid=510,nt=128,tag=key,rounds=N,
                 **q.totals(key if key in Q else 'q0',N))
    folder=a.nvrtc.resolve().parent
    check(digest((folder/'nvrtc-builtins64_132.dll').read_bytes())==
          'b1a3f27ae868e40b2fd6b846bae9488478d735b35fe96baf5d1808ebde2ff12f','builtins')
    os.environ['PATH']=str(folder)+os.pathsep+os.environ['PATH']
    with os.add_dll_directory(str(folder)),tempfile.TemporaryDirectory() as temp:
        lib=issue.tools(a)
        for t,config in CONFIG.items():
            opt=config[-1]
            g=geometry(t)
            src=source(t)
            m={}
            cub,log=d.base.compile_only(lib,src,opt,record=m)
            num=lambda k:int(re.search(r'(\d+) '+k,log)[1])
            m.update(entry='orbit',nt=g['nt'],smem=0,kind='fp',registers=num('registers'),
                     loads=num('bytes spill loads'),stores=num('bytes spill stores'),
                     stack=num('bytes stack frame'),text_sha256=digest(textbytes(cub,'orbit')),
                     optimization=opt,layout=g)
            sites=m['sites']=dict(Counter(i.split()[0].split('.')[0] for i in issue.sass(a,cub,temp)))
            check(m['unit_sha256']==digest(src.encode('ascii')) and digest(cub)==m['cubin_sha256'],'source')
            check(all(bool(sites.get(z,0))==bool(g[z.lower()]) for z in ['OMMA','QMMA']),'SASS')
            print(t,'regs',m['registers'],'spills',m['loads'],m['stores'],m['stack'],'sites',
                    sites.get('OMMA',0),sites.get('QMMA',0),'grid',g['grid'],'nt',g['nt'],flush=True)
            images[t]=cub,m
    check(len({m['cubin_sha256'] for _,m in images.values()})==len(images),'image collision')
    check(all(m['loads']==m['stores']==m['stack']==0 for _,m in images.values()),'spilling')
    return images
if __name__=='__main__':
    a=r.parse(__doc__)
    check(not a.device,'compile only')
    build(a,False)
