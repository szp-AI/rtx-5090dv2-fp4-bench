"""NVRTC compilation and cuobjdump only. Does not load a CUDA driver."""
import os,sys,subprocess,tempfile,gzip,json,re,ctypes as ct
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import warp12_emit as gen
from warp12_emit import need,digest
from stream_protocol import encode
import six_build as compiler
def rebuild(release,tools,file):
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'isolated Windows process')
    need(gen.check(),'sources')
    scr,_=compiler.bind(release)
    tools=tools.resolve(strict=True)
    compile_only=scr.setup(tools)
    old=os.environ.get('PATH','')
    rows={}
    try:
        os.environ['PATH']=str(tools)+os.pathsep+old
        with os.add_dll_directory(str(tools)),tempfile.TemporaryDirectory()as d:
            lib=ct.CDLL(str(tools/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            f=Path(d)/'offline.cubin'
            for key,plan in gen.variants().items():
                record={}
                src=gen.source(*plan)
                blob,log=compile_only(lib,src,'-O3',record=record)
                need(digest(blob)==record['cubin_sha256'] and digest(src.encode('ascii'))==record['unit_sha256'],'original bytes')
                f.write_bytes(blob)
                asm=subprocess.check_output([str(tools/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=45).decode('ascii').replace('\r\n','\n')
                need(str(d)not in asm,'portable assembly')
                def count(phrase):
                    hits=re.findall(r'(\d+) '+phrase,log)
                    need(len(hits)==1,'resource log')
                    return int(hits[0])
                row=dict(reg=count('registers'),stack=count('bytes stack frame'),spillin=count('bytes spill loads'),
                         spillout=count('bytes spill stores'),source=record['unit_sha256'],image=record['cubin_sha256'],
                         ptx=record['ptx_sha256'],text=digest(compiler.tools.code_section(blob)),loops=scr.inspect(asm))
                rows[key]=[row,asm]
                if plan[-1]==64:print('offline',key,row['reg'],[q['count']for q in row['loops']],flush=True)
    finally:os.environ['PATH']=old
    raw=encode(rows)
    if not file.exists():
        with file.open('xb')as f:f.write(gzip.compress(raw,compresslevel=4,mtime=0))
    need(gzip.decompress(file.read_bytes())==raw,'frozen result changed')
    print('CPU compilation',len(rows),len(raw),digest(raw))
def records(file):
    raw=gzip.decompress(file.read_bytes())
    q=json.loads(raw)
    need(encode(q)==raw and set(q)==set(gen.variants()),'source set')
    for key,(meta,asm)in q.items():
        src=gen.source(*gen.variants()[key]).encode('ascii')
        need(digest(src)==meta['source'],'generator changed')
    return q,digest(raw)
if __name__=='__main__':
    need(len(sys.argv)==4,'release, tools and offline disassembly')
    rebuild(*map(Path,sys.argv[1:]))
