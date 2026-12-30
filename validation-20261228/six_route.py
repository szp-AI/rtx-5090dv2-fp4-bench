"""Compile-time source routing checks, no device activity."""
from pathlib import Path
import argparse,sys,os,ctypes as c,re,json
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import six_build as b
from stream_protocol import sha,need,encode,read
CPP=r'''
using u = unsigned;
using wide = unsigned long long;
using Q = unsigned;
struct Pos {u x,y,z;};
struct Source { __device__ constexpr u operator[](int p) const {return u(p);} };
struct Out {
    u g,lane,kind,n;
    wide bits;
    bool valid;
    struct Write {
        Out* dst; u address;
        __device__ constexpr void operator=(float x){
            const u p=address/8192,r=(address/64)%128,c=address%64;
            const u a=r/16,b=c/8,pl=p%3;
            u w=0,slot=0;
            if(pl<2){w=16*pl+4*(a/2)+b/2;slot=2*(a%2)+b%2;}
            else if(dst->kind==0){w=4*a+b/2;slot=4+b%2;}
            else {w=8*(a/2)+b;slot=4+a%2;}
            const u who=4*(r%8)+(c%8)/2;
            const u component=2*((r/8)%2)+c%2;
            const wide flag=1ull<<(slot*4+component);
            if(address>=4177920u || p/3!=dst->g/32 || w!=dst->g%32 || who!=dst->lane ||
               (dst->bits&flag)!=0 || x!=float(4194305u+address))dst->valid=false;
            dst->bits|=flag;
            dst->n++;
        }
    };
    __device__ constexpr Write operator[](u address){return {this,address};}
};
__device__ constexpr void op(float *d,Q a,Q b,u m,u sa,u sb){
    const u p=a/1536, i=(a%1536)/32, j=(b%1536)/32-8, lane=a%32;
    const bool ok=p<510 && i<8 && j<8 && (b/1536)==p && b%32==lane &&
                  m==p*9+i && sa==p*9+8 && sb==p*9+8;
    for(u k=0;k<4;++k){
        u r=16*i+lane/4+8*(k>>1),c=8*j+2*(lane%4)+k%2;
        float tag=float(1+p*8192+r*64+c);
        d[k]=!ok?-1.0f:d[k]==0.0f?tag:d[k]==tag?tag+4194304.0f:-1.0f;
    }
}
'''

def common(src,plan):
    # Reducing only the order of six independent destination updates and
    # unroll count must give identical source within each orientation.
    rx=r'op\(d\[(\d+)\],a\d\[\d\],b\d\[\d\],m\d\[\d\],s\d,s\d\);'
    groups=list(re.finditer(rx,src))
    need(''.join(z[1] for z in groups)==plan['o']*3,'short x2 and long x1')
    lines=[z[0] for z in groups]
    need(lines[:6]==lines[6:12]==lines[12:],'operation identity')
    ordered=iter(sorted(lines[:6])*3)
    src=re.sub(rx,lambda _:next(ordered),src)
    return b.tools.replace_one(src,'#pragma unroll '+str(plan['u'])+'\n','#pragma unroll 64\n')
def identity(program,release):
    _,q=b.bind(release)
    cases=b.cases();refs={m:b.source(q,**cases[m+'_012345_64']) for m in ('h','v')}
    for k,p in cases.items():
        if k.startswith('control_'):continue
        src=b.source(q,**p)
        need(sha(src.encode('ascii'))==program['details'][k][0],'image binding')
        need(common(src,p)==refs[p['m']],'common routing')
    return refs
def changed(src,m,w,mutation=None,smoke=False):
    need(src.count('unsigned n){')==1 and src.rstrip().endswith('}'),'body')
    body=src.split('unsigned n){')[1].strip()[:-1]
    mv='asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));'
    for old,new in [('return;','return false;'),('k<65536;','k<2;'),(mv,'cta=bi.x;tid=ti.x;')]:
        body=b.tools.replace_one(body,old,new)
    for x,y in [('blockDim','bd'),('gridDim','gd'),('blockIdx','bi'),('threadIdx','ti')]:
        body=body.replace(x+'.',y+'.')
    if mutation:
        x,y=mutation;need(x in body,'fixture')
        body=body.replace(x,y,1)
    h=0 if m=='h' else 1
    tests=[0] if smoke or mutation else [bundle*32+j for bundle in (0,169) for j in range(32)]
    checks='\n'.join(f'    static_assert(test({warp}), "incorrect address routing");' for warp in tests)
    return CPP+f"""
__device__ constexpr bool route(u warp,u lane,u n){{
    Pos bd={{{w},1,1}},gd={{{174080//w},1,1}},bi={{warp/{w//32},0,0}},ti={{(warp%{w//32})*32+lane,0,0}};
    Source panels,desc;
    Out out={{warp,lane,{h},0,0,true}};
    {body}
    return out.valid && out.n==24 && out.bits==((1ull<<24)-1);
}}
__device__ constexpr bool test(u w){{
    for(u f=0;f<32;f++)
        if(!route(w,f,1) || !route(w,f,32768))return false;
    return true;
}}
extern "C" __global__ void oracle() {{
{checks}
}}
"""
def verify(release,nv,smoke):
    bundle=read(here/'six_study.json.gz')
    refs=identity(bundle,release)
    scr,_=b.bind(release)
    compile_only=scr.setup(nv)
    prev=os.environ.get('PATH','')
    records=[];bad=0
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'isolated host')
    try:
        os.environ['PATH']=str(nv)+os.pathsep+prev
        with os.add_dll_directory(str(nv)):
            lib=c.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for m,src in refs.items():
                for width in (64,128,256,512):
                    text=changed(src,m,width,smoke=smoke);stamp={}
                    compile_only(lib,text,'-O3',record=stamp,ptx_only=True)
                    records.append([m,width,sha(src.encode('ascii')),sha(text.encode('ascii')),stamp['ptx_sha256']])
                    print('compiled address test',m,width,flush=True)
                    if smoke:return
                for change in [('a0[0]=panels[','a0[0]=panels[32+'),('b0[0]=panels[','b0[0]=panels[1+'),
                    ('a1[0]=panels[','a1[0]=panels[32+'),('b1[0]=panels[','b1[0]=panels[1+'),
                    ('s1=desc[','s1=desc[9+'),('m1[0]=desc[','m1[0]=desc[1+'),
                    ('col+k%2]=d[0][k]','col+k%2]=d[1][k]'),('out[op1*8192','out[8+op1*8192'),
                    ('cta=bi.x;tid=ti.x;','cta=bi.x;tid=ti.x+1;'),('op1=bundle*3+2','op1=bundle*3+1')]:
                    code=changed(src,m,64,mutation=change)
                    try:compile_only(lib,code,'-O3',record={},ptx_only=True)
                    except RuntimeError as exc:
                        if 'incorrect address routing' not in str(exc):raise
                        bad+=1
                    else:raise ValueError('mutation did not break check')
    finally:os.environ['PATH']=prev
    need(len(records)==8 and bad==20,'address checks')
    return dict(format='six-routing-1',records=records,negative=bad,bundles=[0,169],
        threads=8*64*32*2,words=8*64*32*2*24,branches=[1,32768],iterations=[2,2],measured=None)
if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('release',type=Path);args.add_argument('tools',type=Path)
    args.add_argument('--smoke',action='store_true');args.add_argument('--write',action='store_true')
    opts=args.parse_args()
    result=verify(opts.release.resolve(),opts.tools.resolve(),opts.smoke)
    if result:
        path=here/'six_route.json'
        if opts.write:
            with path.open('xb') as f:f.write(encode(result)+b'\n')
        need(read(path)==result,'unmatched checks')
        print('Verified',result['words'],'writes and',result['negative'],'mutations. No arithmetic executed.')

