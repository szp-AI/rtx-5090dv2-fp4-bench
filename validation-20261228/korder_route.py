"""Compile-time cross-check of the exact generated K780 coordinate expressions."""
from pathlib import Path
import sys,os,ctypes as c
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import fp4_choices,korder_build as build
from stream_protocol import need,sha,read,encode,save
def render(source,bad=None):
    prefix,suffix=source.split(build.MARK)
    parts=[]
    for tag in build.CASES:
        text=build.program(tag,source)
        need(text.startswith(prefix) and text.endswith(suffix),'only matrix address expression changes')
        body=text[len(prefix):-len(suffix)]
        if tag=='pp' and bad=='row':body=body.replace('const int j =','const int j = 1+',1)
        if tag=='ii' and bad=='fold':body=body.replace('FZ ?', 'false ?')
        parts.append(f'__device__ constexpr int at_{tag}(int pp,bool FZ){{constexpr int MI=5;{body}return j*5+i;}}')
        for fold in [False,True]:
            for pp,(i,j) in enumerate(build.order(tag,fold)):
                parts.append(f'static_assert(at_{tag}({pp},{int(fold)})=={5*j+i},"wrong matrix cell");')
    return '\n'.join(parts)+'\nextern "C" __global__ void dummy(){}\n'
def verify(release,nv):
    src=build.upstream.source()
    _,_,scr,_=fp4_choices.setup(release)
    run=scr.setup(nv);before=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(nv)+os.pathsep+before
        with os.add_dll_directory(str(nv)):
            lib=c.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            unit=render(src);meta={}
            run(lib,unit,'-O1',record=meta,ptx_only=True)
            for bad in ['row','fold']:
                try:run(lib,render(src,bad),'-O1',record={},ptx_only=True)
                except RuntimeError as err:
                    if 'wrong matrix cell' not in str(err):raise
                else:raise ValueError('missed mutation')
    finally:os.environ['PATH']=before
    return dict(assertions=unit.count('static_assert('),negative=2,unit=sha(unit.encode()),
                ptx=meta['ptx_sha256'],machine_table=sha((root/'korder_build.json').read_bytes()),gpu_run=False)
if __name__=='__main__':
    d=verify(*[Path(p).resolve() for p in sys.argv[1:3]])
    path=root/'korder_route.json'
    if path.exists():need(d==read(path),'recompile')
    else:save(path,d,False)
    print(d['assertions'],'coordinate assertions,',d['negative'],'invalid expressions detected')
