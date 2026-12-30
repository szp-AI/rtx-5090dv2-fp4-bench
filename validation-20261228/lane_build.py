"""Generate and compile reordered 16-fragment programs on the host only."""
from pathlib import Path
import os,sys,subprocess,re,base64,gzip,tempfile,ctypes as c
HERE=Path(__file__).resolve().parent
ROOT=HERE
sys.path.insert(0,str(ROOT))
import six_build
from stream_protocol import need,sha,encode,read
from image_scope import elf
SOURCE='8cbd402cc6fb6d7af733b902395920280d3e00bcc3ed4bd8c26ca915a880b8b0'
P0=(0,3,1,2)
P1=(1,2,0,3)
def design():
    out={}
    for size in (2,4):
        for mask in range(16):
            key=str(size)+'_'+format(mask,'04b')
            rows=[(P0,P1)[int(bit)]for bit in key[2:]]
            order=tuple(4*r+rows[r][c]for start in range(0,4,size)
                        for c in range(4) for r in range(start,start+size))
            need(sorted(order)==list(range(16)),'fragment permutation')
            out[key]=order
    return out
def unit(order):
    src=(ROOT/'basis_q0.cu').read_text('ascii')
    need(sha(src.encode('ascii'))==SOURCE,'q0 program')
    l=src.index('    #pragma unroll 16\n')
    i=src.index('    op(acc[0],')
    j=src.index('    }\n    {',i)
    lines=src[i:j].splitlines(keepends=True)
    need(len(lines)==16 and all(z.startswith('    op(acc['+str(n)+'],')for n,z in enumerate(lines)),'commands')
    need(len(order)==16 and all(type(t)is int for t in order) and sorted(order)==list(range(16)),'permutation')
    direct=''.join(lines)
    middle=''.join(lines[i] for i in order)
    return (src[:l]+'    #pragma unroll 1\n    for(int k=0;k<n/8;k++){\n'+direct+middle*14+direct+
            '    }\n    if(n==1){\n'+direct*2+'    }\n'+src[j+6:])
def programs():
    return {name:unit(x)for name,x in design().items()}
def build(root,nv,orders):
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'isolated host')
    root=root.resolve(strict=True);nv=nv.resolve(strict=True)
    scr,_=six_build.bind(root)
    only=scr.setup(nv);old=os.environ.get('PATH','');rows={}
    try:
        os.environ['PATH']=str(nv)+os.pathsep+old
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as folder:
            lib=c.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for name,order in orders.items():
                src=unit(order);record={}
                blob,log=only(lib,src,'-O3',record=record)
                need(sha(blob)==record['cubin_sha256'] and sha(src.encode('ascii'))==record['unit_sha256'],'identity')
                f=Path(folder)/'b.cubin';f.write_bytes(blob)
                txt=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=45).decode('ascii')
                pos,n=elf(blob)['.text.orbit']
                def val(t):return int(re.search(r'(\d+) '+t,log)[1])
                res=[val(key)for key in ('registers','bytes stack frame','bytes spill loads','bytes spill stores')]
                info=dict(stats=res,source=record['unit_sha256'],ptx=record['ptx_sha256'],image=sha(blob),
                          text=sha(blob[pos:pos+n]),loops=scr.inspect(txt))
                rows[name]=[src,info,base64.b64encode(blob).decode('ascii'),txt.replace('\r\n','\n')]
    finally:os.environ['PATH']=old
    return rows

if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('lane_build.py BASE TOOLS CACHE.json.gz')
    target=Path(sys.argv[3])
    rows=build(Path(sys.argv[1]),Path(sys.argv[2]),design())
    if not target.exists():
        with target.open('xb')as f:f.write(gzip.compress(encode(rows),mtime=0))
    need(read(target)==rows,'recompiled programs')
    print('32 host compilations. No device calls.')
