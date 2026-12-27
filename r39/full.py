"""Compile an offline K780 calculation including the original result selection.
No miner, wallet, proof submission, network, device access or settings.
Uses the pinned source tree, local NVRTC and the archived R26/R29/R32 patches.
"""
from pathlib import Path
import os,sys,ctypes as c,hashlib,json,re,tempfile,collections
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'g1'))
import k780_build32 as build
from k780_build32 import d,issue,digest,check,textbytes
import k780_inputs32 as inputs
from k780_run32 import load
import numpy as np

SPECS={
 'upstream':(0,0,0,0),
 'u6v':(0,0,0,0),
 'r26p4':(4,0,0,0),
 'r26v4':(4,1,0,0),
 'r29ahead':(0,0,3,0),
 'r29both':(4,0,3,0),
 'r32packet':(0,0,3,1),
 'r32compact':(0,0,3,2),
 'r32spread':(0,0,3,3),
 'r32map':(0,0,3,4)}
PINS={
  'kernels/kernel780.cu':'2cc564315d2387ea75825a3e897749e2b4224b909edc4869f00c6bdf064ab86b',
  'blake3.cuh':'144ac47003f5b7af6e5f4b99bf2eda0ae209705bfc26b7cd1a1879967b3b1ef7',
  'blake3_constants.hpp':'1c604c907521da0427df2a35d09141be3d9d93aaf6551622bab90b544cf9f802'}
VARIANT='2e6866b5b23b5704bd46a61780422cbfb62e41f1dc5f28bfda607737040dc4d3'
# Minimal register array adapter, substituting only the CuTe container API.
# The hash routine and the result comparison are the pinned upstream text.
SHIM="""
using uint64_t = unsigned long long;
#define CUTLASS_DEVICE __device__ __forceinline__
#define CUTLASS_PRAGMA_UNROLL _Pragma("unroll")
namespace cute {
template<int N> struct Int {};
template<int N> struct Tensor {
    uint32_t x[N];
    CUTLASS_DEVICE uint32_t& operator()(int i){ return x[i]; }
    CUTLASS_DEVICE const uint32_t& operator()(int i) const { return x[i]; }
};
template<class T, int N> CUTLASS_DEVICE Tensor<N> make_tensor(Int<N>){return Tensor<N>{};}
template<class T, int N> CUTLASS_DEVICE Tensor<N> make_tensor_like(const Tensor<N>&){return Tensor<N>{};}
template<int M,int N> CUTLASS_DEVICE void copy(const Tensor<M>& src,Tensor<N>& dst){
    static_assert(M<=N);
    #pragma unroll
    for(int i=0;i<M;i++)dst(i)=src(i);
}
}
"""
def read_source(base):
    folder=base/'third_party/pearl/miner/pearl-gemm/csrc/blake3'
    texts={}
    for name,h in PINS.items():
        text=((base if '/' in name else folder)/name).read_text('utf8')
        check(digest(text.encode())==h,'source '+name)
        texts[name]=text
    old,variants,_=build.files(base)
    check(texts['kernels/kernel780.cu']==old['kernels/kernel780.cu'] and
          digest(variants[-1].encode())==VARIANT,'patches')
    constants=texts['blake3_constants.hpp'].split('using u32 =',1)[1]
    impl=texts['blake3.cuh'].split('using namespace cute;',1)[1]
    common=d.base.preamble+SHIM+'using u32 ='+constants+'\nusing namespace cute;'+impl+'\n'
    return common,texts['kernels/kernel780.cu'],variants[-1]

def unit(code,t,dump):
    common,org,mod=code
    ap,vec,bc,patch=SPECS[t]
    opts=f'#define K780_AP {ap}\n#define K780_VEC {vec}\n#define K780_BC {bc}\n#define K780_R32 {patch}\n'
    src=org if t=='upstream' else mod
    body=src[src.index('// Placement knobs' if t=='upstream' else '// R29:'):src.index('__global__ void build_pairs')]
    sym='__global__ __launch_bounds__(NT, 1) void kernel('
    check(body.count(sym)==1 and body.count('blake3::compress_msg_block_u32')==1,'K780 entry')
    body=body.replace(sym,'extern "C" '+sym)
    if dump:
        i=body.index('      bool good = true;')
        j=body.index('    }\n',body.index('        if (at < uint32_t(p.cap))'))+6
        body=body[:i]+'''      #pragma unroll
      for(int j=0;j<8;++j)p.ids[((tile-p.tile0)*NT+threadIdx.x)*8+j]=digest(j);
'''+body[j:]
    check(body.count('namespace K780_NS {')==1,'namespace')
    return opts+common+body+'}\n'

def compile_images(a):
    loc=a.nvrtc.resolve().parent
    check(digest((loc/'nvrtc-builtins64_132.dll').read_bytes())==
          'b1a3f27ae868e40b2fd6b846bae9488478d735b35fe96baf5d1808ebde2ff12f','builtins')
    os.environ['PATH']=str(loc)+os.pathsep+os.environ['PATH']
    code=read_source(a.source.resolve().parent.parent)
    images={};duplicates={}
    with os.add_dll_directory(str(loc)),tempfile.TemporaryDirectory() as tmp:
        lib=issue.tools(a)
        for t in SPECS:
            for dump in (False,True):
                name=t+('_check' if dump else '')
                src=unit(code,t,dump)
                m={}
                cub,log=d.base.compile_only(lib,src,'-O1',record=m)
                def n(k):return int(re.search(r'(\d+) '+k,log)[1])
                sites=collections.Counter(x.split()[0].split('.')[0] for x in issue.sass(a,cub,tmp))
                m.update(sites=dict(sites),entry='kernel',kind='k',nt=256,smem=96272+512*SPECS[t][0],
                  registers=n('registers'),loads=n('bytes spill loads'),stores=n('bytes spill stores'),
                  stack=n('bytes stack frame'),text_sha256=digest(textbytes(cub,'kernel')))
                check(sites['IMMA']>=160 and m['cubin_sha256']==digest(cub) and m['unit_sha256']==digest(src.encode()),'work')
                identical=next((k for k,(_,v) in images.items() if v['text_sha256']==m['text_sha256']),None)
                if identical:duplicates[name]=identical
                print(name,m['registers'],m['loads'],m['stores'],m['stack'],sites['IMMA'],identical or '-',flush=True)
                images[name]=cub,m
    return images,duplicates
if __name__=='__main__':
    args=build.r.parse(__doc__)
    check(not args.device,'compile-only')
    images,aliases=compile_images(args)
    j=dict(aliases=aliases,images={k:v[1] for k,v in images.items()})
    print('offline',len(images),'images')
    (root/'compiled_local.json').write_text(json.dumps(j,indent=2),encoding='utf-8')
