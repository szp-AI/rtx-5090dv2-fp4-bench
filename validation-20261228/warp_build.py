"""Observational FP4 variants. Only SM identifiers, device ticks and clocks.
Offsets are for the current invocation. Do not infer instructions/cycle from
a count of overlapping intervals. No driver access in this compiler script.
"""
from pathlib import Path
import ctypes as c,json,os,sys,subprocess,tempfile,re
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import *
import fp4_choices as compiler
TAGS=['q0','p2x4w8u32r','p4x2w8u32r','c4x64']
MARK=r'''
using T=unsigned long long;
__device__ __forceinline__ void stamp_warp(volatile T* v, const int k){
    __syncwarp();
    if((threadIdx.x&31)==0){
        const unsigned idx=(blockIdx.x*blockDim.x+threadIdx.x)/32;
        unsigned sm;
        T tick,cycles;
        asm volatile("mov.u32 %0, %%smid;\n\t"
                     "mov.u64 %1, %%globaltimer;\n\t"
                     "mov.u64 %2, %%clock64;"
                     : "=r"(sm),"=l"(tick),"=l"(cycles) :: "memory");
        v[6*idx+k+0]=sm;
        v[6*idx+k+1]=tick;
        v[6*idx+k+2]=cycles;
    }
    __syncwarp();
}
'''
def marked(src):
    key='extern "C" __global__'
    head,_,rest=src.partition(key)
    need(rest and 'return;' in rest,'entry')
    rest=compiler.replace_one(rest,'unsigned n){','unsigned n,volatile T *trace){')
    rest=compiler.replace_one(rest,'return;','return;\n    stamp_warp(trace,0);')
    need(rest.rstrip().endswith('}'),'end')
    return head+MARK+key+rest.rstrip()[:-1]+'    stamp_warp(trace,3);\n}\n'
def compile_warps(release,nv):
    inp=compiler.setup(release)
    scr=inp[2];only=scr.setup(nv)
    prev=os.environ.get('PATH','')
    spec=compiler.candidates()
    ref=read(root/'stream_plan.json')['arms']
    spec['c4x64']=dict(base='c4x64',scale='e8x4')
    bins={};arms={}
    try:
        os.environ['PATH']=str(nv)+os.pathsep+prev
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as tmp:
            lib=c.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for name in TAGS:
                clean,grid,nt=compiler.unit(inp,spec[name])
                for flag,src in enumerate((clean,marked(clean))):
                    key=name+('_m' if flag else '')
                    record={}
                    cub,log=only(lib,src,'-O3',record=record)
                    path=Path(tmp)/'probe.cubin';path.write_bytes(cub)
                    asm=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(path)],timeout=30).decode('ascii')
                    loops=scr.inspect(asm)
                    def q(n):return int(re.search(r'(\d+) '+n,log)[1])
                    arm=dict(image=sha(cub),grid=grid,nt=nt,reg=q('registers'),warps=grid*nt//32,
                        loads=q('bytes spill loads'),stores=q('bytes spill stores'),stack=q('bytes stack frame'),
                        loops=loops,source=sha(src.encode('ascii')),text=sha(compiler.code_section(cub)))
                    need(arm['image']==record['cubin_sha256'] and arm['source']==record['unit_sha256'],'compiled identity')
                    if not flag:need(arm['image']==ref[name]['image'],'control')
                    need(arm['stack']==arm['loads']==arm['stores']==0,'instrumentation spills')
                    if flag:need(sorted(x['mma'] for x in loops)==sorted(x['mma'] for x in arms[name]['loops']),'inner MMA count')
                    print(key,arm['reg'],arm['warps'],arm['loads'],arm['stores'],arm['stack'],flush=True)
                    arms[key]=arm;bins[key]=cub
    finally:os.environ['PATH']=prev
    return arms,bins
if __name__=='__main__':
    a,_=compile_warps(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
    path=Path(sys.argv[3])
    if path.is_file():need(a==read(path),'recompile')
    else:print(save(path,a,False))
