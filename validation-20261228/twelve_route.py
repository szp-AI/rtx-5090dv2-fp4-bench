"""Check generated addresses at compile time with symbolic operands, using NVRTC only.
A successful address test is not device arithmetic or a performance result.
"""
from pathlib import Path
import sys,os,re,ctypes as c
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import need,sha,read,save,encode
import twelve_build as build
import fp4_choices as tools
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
            u w=(a/2)*4+(b/2), slot=pl*4+(a%2)*2+b%2;
            if(dst->kind<2){
                if(pl==2)slot=8+(a%2)*2+(b%2);
                else if(dst->kind==0){w=8*pl+(a/2)*2+b/4;slot=(a%2)*4+b%4;}
                else {w=8*pl+(a/4)*4+b/2;slot=(a%4)*2+b%2;}
            }
            const u who=4*(r%8)+(c%8)/2;
            const u component=2*((r/8)%2)+c%2;
            const wide flag=1ull<<(slot*4+component);
            if(address>=4177920u || p/3!=dst->g/16 || w!=dst->g%16 || who!=dst->lane ||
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
def transformed(s,m,w,negative=None):
    need(s.count('unsigned n){')==1,'entry signature')
    b=s.split('unsigned n){')[1].strip()
    need(b.endswith('}'),'body')
    b=b[:-1]
    b=tools.replace_one(b,'return;','return false;')
    b=tools.replace_one(b,'k<65536;','k<2;')
    for original,fake in [('blockDim','bd'),('gridDim','gd'),('blockIdx','bi'),('threadIdx','ti')]:
        b=b.replace(original+'.',fake+'.')
    if negative is not None:
        a,z=negative;need(a in b,'negative injection')
        b=b.replace(a,z,1)
    return CPP+f'''
__device__ constexpr bool route(u warp,u lane,u n){{
    Pos bd={{{w*32},1,1}},gd={{{2720//w},1,1}},bi={{warp/{w},0,0}},ti={{(warp%{w})*32+lane,0,0}};
    Source panels,desc;
    Out out={{warp,lane,{build.LAYOUT.index(m)},0,0,true}};
    {b}
    return out.valid && out.n==48 && out.bits==((1ull<<48)-1);
}}
__device__ constexpr bool test(u w){{
    for(u f=0;f<32;f++)
        if(!route(w,f,1) || !route(w,f,32768))return false;
    return true;
}}
extern "C" __global__ void oracle() {{
'''+'\n'.join(f'    static_assert(test({bundle*16+j}), "incorrect address routing");'
                for bundle in (0,169) for j in range(16))+'\n}\n'

def verify(release,nv,limit=False):
    _,_,scr,template=tools.setup(release)
    only=scr.setup(nv)
    fixed=read(root/'twelve_build.json')
    rows=fixed['cases']
    need(build.report(rows)==fixed,'frozen inputs')
    old=os.environ.get('PATH','')
    result={};bad=0;seen=set()
    try:
        os.environ['PATH']=str(nv)+os.pathsep+old
        with os.add_dll_directory(str(nv)):
            lib=c.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for key in fixed['selected']:
                plan=rows[key]['plan']
                src=build.source(template,**plan)
                need(sha(src.encode('ascii'))==rows[key]['source'],'source revision')
                s=transformed(src,plan['m'],plan['w'])
                if limit:
                    s='\n'.join(x for x in s.splitlines() if 'static_assert' not in x or 'test(0)' in x)+'\n'
                rec={}
                only(lib,s,'-O3',record=rec,ptx_only=True)
                result[key]=dict(source=rows[key]['source'],route=sha(s.encode('ascii')),ptx=rec['ptx_sha256'])
                if limit:return result
                print('checked',key,flush=True)
                if plan['m'] in seen:continue
                seen.add(plan['m'])
                for change in [('a0[0]=panels[','a0[0]=panels[32+'),('b0[0]=panels[','b0[0]=panels[1+'),
                               ('s0=desc[','s0=desc[9+'),('m0[0]=desc[','m0[0]=desc[1+'),
                               ('col+k%2]=d[0][k]','col+k%2]=d[1][k]'),('out[op0*8192','out[8+op0*8192')]:
                    ck=transformed(src,plan['m'],plan['w'],change)
                    ck='\n'.join(x for x in ck.splitlines() if 'static_assert' not in x or 'test(0)' in x)+'\n'
                    try:only(lib,ck,'-O3',record={},ptx_only=True)
                    except RuntimeError as exc:
                        if 'incorrect address routing' not in str(exc):raise
                        bad+=1
                    else:raise ValueError('unnoticed change')
    finally:os.environ['PATH']=old
    need(len(result)==len(fixed['selected']) and bad==18,'coverage')
    return dict(images=result,layouts_checked=sorted(seen),negative=bad,arithmetic=False,gpu_run=False,
                bundles=[0,169],warps_per_bundle=16,lanes_per_warp=32,branch_iterations=[2,2])

if __name__=='__main__':
    smoke='--smoke' in sys.argv[3:]
    doc=verify(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),smoke)
    if smoke:print('SMOKE',len(doc))
    else:
        dest=root/'twelve_route.json'
        if dest.exists():need(read(dest)==doc,'rebuild')
        else:save(dest,doc,False)
        print('routes checked',len(doc['images']),doc['negative'],sha(encode(doc)))
