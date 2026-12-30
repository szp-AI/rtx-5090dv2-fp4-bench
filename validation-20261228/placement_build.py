"""Compile only. Separate diagnostic entry point, no device interfaces."""
from pathlib import Path
import re,sys,os,gzip,tempfile,subprocess,ctypes as c,base64
sys.path.insert(0,str(Path(__file__).resolve().parent))
from stream_protocol import need,sha,encode,read
import six_build,fp4_choices as fp,six_study as st
from image_scope import elf
ROOT=Path(__file__).resolve().parent
NAMES=('original','entry','exit','both','or','xor')
PARENT='08a5694b0df43dc9859ec032bb802128b3fdd343a96c86957a85261d2310f085'
IMAGE='2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2'
def change(s,name):
    need(name in NAMES and sha(s.encode('ascii'))==PARENT,'c8x64')
    if name=='original':return s
    tag={'or':'|','xor':'^'}.get(name,'+')
    def stamp(i):
        return f'''    if((threadIdx.x%32)==0 && (control&{1<<i}u)){{
        unsigned sm;
        unsigned long long g;
        asm volatile("mov.u32 %0, %%smid; mov.u64 %1, %%globaltimer;" : "=r"(sm),"=l"(g) :: "memory");
        const unsigned j=blockIdx.x*8+threadIdx.x/32+{8160*i}u;
        const uint4 mark={{sm,(control<<16){tag}j,(unsigned)g,(unsigned)(g>>32)}};
        marks[j]=mark;
    }}
'''
    x=fp.replace_one(s,'void orbit(','void trace_orbit(')
    x=fp.replace_one(x,'unsigned n){','unsigned n, uint4* __restrict__ marks, unsigned control, unsigned slots){')
    guard='slots!=16320u || marks==nullptr || ((unsigned long long)marks&15ull)!=0 || control<4u || control>65535u || '
    x=fp.replace_one(x,'if(blockDim.x','if('+guard+'blockDim.x')
    if name!='exit':x=fp.replace_one(x,'    const int tile=',stamp(0)+'    const int tile=')
    if name!='entry':x=x.rstrip()[:-1]+stamp(1)+'}\n'
    return x

def build(release,nv):
    return compile_units(release,nv,NAMES,change)

def compile_units(release,nv,names,transform):
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'isolated Windows compiler')
    release=release.resolve(strict=True);nv=nv.resolve(strict=True)
    scr,_=six_build.bind(release)
    src,grid,nt=fp.unit(fp.setup(release),dict(base='c8x64',scale='e8x4'))
    need(grid==1020 and nt==256 and sha(src.encode('ascii'))==PARENT,'reference')
    only=scr.setup(nv);old=os.environ.get('PATH','');out={}
    try:
        os.environ['PATH']=str(nv)+os.pathsep+old
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as work:
            lib=c.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for name in names:
                unit=transform(src,name);rec={}
                obj,log=only(lib,unit,'-O3',record=rec)
                entry='orbit' if name=='original' else 'trace_orbit'
                need(sha(obj)==rec['cubin_sha256'] and sha(unit.encode('ascii'))==rec['unit_sha256'],'compiler')
                if name=='original':need(sha(obj)==IMAGE,'original binary identity')
                f=Path(work)/'probe.cubin';f.write_bytes(obj)
                txt=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=45).decode('ascii')
                lp,=scr.inspect(txt)
                pos,n=elf(obj,entry)['.text.'+entry]
                need(lp['mma']==256 and len(lp['destinations'])==4,'source chain')
                def value(k):return int(re.search(r'(\d+) '+k,log)[1])
                stats=[value(t) for t in ('registers','bytes stack frame','bytes spill loads','bytes spill stores')]
                info=dict(stats=stats,source=rec['unit_sha256'],ptx=rec['ptx_sha256'],image=sha(obj),
                          text=sha(obj[pos:pos+n]),entry=entry,loop=lp)
                out[name]=[unit,info,base64.b64encode(obj).decode('ascii'),txt.replace('\r\n','\n')]
    finally:os.environ['PATH']=old
    return out
if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('placement_build.py BASE TOOLS CACHE.json.gz')
    path=Path(sys.argv[3])
    q=build(Path(sys.argv[1]),Path(sys.argv[2]))
    if path.exists():need(read(path)==q,'host rebuild mismatch')
    else:
        with path.open('xb') as f:f.write(gzip.compress(encode(q),mtime=0))
    need(read(path)==q,'cache replay')
    print('Compiled',len(q),'SM120a images. No launches.')
