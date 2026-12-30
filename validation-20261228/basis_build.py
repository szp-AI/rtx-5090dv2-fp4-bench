"""Host-only crossed experiment on the sealed q0 and c8x64 programs."""
from pathlib import Path
import base64,sys,os,tempfile,subprocess,ctypes as c,re,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from stream_protocol import sha,read,need,encode
from image_scope import elf
import six_build,fp4_choices as fp
SELECTORS=('0x7654','0x7250','0x3610','0x3254')
SEALED={
    'q0':('3966b6d90dfb73cfc9e13bb72b591bf194e87da048c22e621e614cb7be2fecf3',
          '65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30'),
    'c8x64':('08a5694b0df43dc9859ec032bb802128b3fdd343a96c86957a85261d2310f085',
             '2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2')
}
def plans():
    d={}
    for tag,k in [('q0',4),('c8x64',2)]:
        for late in [0,1]:
            for mask in range(1<<k):
                for shared in ([0,1] if mask.bit_count()>=2 else [0]):
                    d[f'{tag}_{late}_{mask}_{shared}']=(tag,late,mask,shared)
    need(len(d)==64,'catalog')
    return d

def transform(src,tag,late,mask,shared):
    need(sha(src.encode('ascii'))==SEALED[tag][0],'baseline')
    extra=''
    for i in range(4 if tag=='q0' else 2):
        if not mask&(1<<i):continue
        choice=SELECTORS[0 if shared else i]
        extra+=f'    unsigned sc{i}; asm volatile("prmt.b32 %0,%1,%1,{choice};" : "=r"(sc{i}) : "r"(s));\n'
        m=f'm[{i}]' if tag=='q0' else f'm{i}'
        need(src.count(m+',s,s);')==(4 if tag=='q0' else 6),'row scale')
        src=src.replace(m+',s,s);',m+f',sc{i},s);')
    key='    #pragma unroll 16\n' if tag=='q0' else '        if(n==1){'
    src=fp.replace_one(src,key,extra+key)
    if not late:return src
    start=src.index('    const int l=' if tag=='q0' else '    const int tile=')
    pos=src.rindex('    #pragma unroll\n    for(int j=0;')
    math=src[start:src.index('    panels+=',start)].replace('const int ','const unsigned ')
    assignment='out+='+('blockIdx.x'if tag=='q0'else 'tile')+'*8192;'
    head=fp.replace_one(src[:pos],' '+assignment,'')
    return head+'    {\n'+math+'    '+assignment+'\n'+src[pos:].rstrip()[:-1]+'    }\n}\n'

def build(root,nv):
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'isolated host')
    root=root.resolve(strict=True);nv=nv.resolve(strict=True)
    scr,_=six_build.bind(root)
    args=fp.setup(root)
    original={tag:fp.unit(args,dict(base=tag,scale='e8x4'))[0] for tag in SEALED}
    only=scr.setup(nv);old=os.environ.get('PATH','');rows={}
    try:
        os.environ['PATH']=str(nv)+os.pathsep+old
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as folder:
            lib=c.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for name,plan in plans().items():
                tag,late,mask,shared=plan;src=transform(original[tag],*plan);record={}
                blob,log=only(lib,src,'-O3',record=record)
                need(sha(blob)==record['cubin_sha256'] and sha(src.encode('ascii'))==record['unit_sha256'],'identity')
                if late==mask==0:need(sha(blob)==SEALED[tag][1],'original binary')
                f=Path(folder)/'b.cubin';f.write_bytes(blob)
                txt=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=45).decode('ascii')
                pos,n=elf(blob)['.text.orbit']
                def val(t):return int(re.search(r'(\d+) '+t,log)[1])
                res=[val(key)for key in ('registers','bytes stack frame','bytes spill loads','bytes spill stores')]
                info=dict(stats=res,source=record['unit_sha256'],ptx=record['ptx_sha256'],image=sha(blob),
                          text=sha(blob[pos:pos+n]),loops=scr.inspect(txt))
                rows[name]=[src,info,base64.b64encode(blob).decode('ascii'),txt.replace('\r\n','\n')]
                if len(rows)%16==0:print('compiled',len(rows),flush=True)
    finally:os.environ['PATH']=old
    return rows
if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('basis_build.py BASE TOOLS CACHE.json.gz')
    out=Path(sys.argv[3])
    rows=build(Path(sys.argv[1]),Path(sys.argv[2]))
    if not out.exists():
        with out.open('xb')as f:f.write(gzip.compress(encode(rows),mtime=0))
    need(read(out)==rows,'recompile mismatch')
    print('64 objects, no application execution.')
