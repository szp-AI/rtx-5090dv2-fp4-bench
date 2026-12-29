"""Register count, disassembly, overwrite-free matrix chains, and timer placement."""
from pathlib import Path
import re,sys,os,ctypes as c,tempfile,subprocess,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shape72 as s,image69,flow67
from shape72 import BASE,HERE,need,sha,enc,unit
def diagnostics(blob,tool,reg,tag):
    data=flow67.disassemble(blob,tool)
    need([n['mma'] for n in data['loops']]==[256,16],'unroll')
    if tag=='flex':
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/'arith.cubin';f.write_bytes(blob)
            raw=subprocess.check_output([str(tool/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=35).decode('ascii')
        ops={int(a,16):b.strip() for a,b in re.findall(r'/\*([0-9a-fA-F]+)\*/\s+([^;/]+);',raw)}
        loc={word:[i for i,v in ops.items() if word in v] for word in
            ['SR_GLOBALTIMERLO','SR_CLOCKLO','SR_VIRTUALSMID','BAR.SYNC','STG.E.128']}
        print('Markers',loc,'stores',data['stores'])
        need(data['stores']==68 and sum('STG.E ' in v for v in ops.values())==64,'writes')
        for name,n in zip(loc,[1,1,2,1,2],strict=True):
            need(len(loc[name])==2*n and loc[name][n-1]<data['loops'][0]['start'] and
                loc[name][n]>data['loops'][1]['end'],'unplaced '+name)
        rec=image69.marked_projection(data,reg)
    else:
        loc={};rec=flow67.project(data,reg)
    return dict(loops=data['loops'],matrix=rec,replay=flow67.verify(rec),stores=data['stores'],locations=loc)
def build(folder,plan):
    plan60=s.prior.prior.controls()
    import screen60
    compile=screen60.setup(folder);binaries={};snap={}
    old=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(folder)+os.pathsep+old
        with os.add_dll_directory(str(folder)):
            nv=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for tag in ['q0','fused','flex']:
                src=(BASE/'r61/q0.cu').read_text('ascii') if tag=='q0' else unit(tag=='fused')
                m={}
                blob,log=compile(nv,src,'-O3',record=m)
                def field(k):return int(re.search(r'(\d+) '+k,log)[1])
                reg=field('registers')
                need(0<reg<=168 and not any(field('bytes '+k) for k in ('stack frame','spill stores','spill loads')),'registers')
                source=sha(src.encode('ascii'))
                need(sha(blob)==m['cubin_sha256'] and m['unit_sha256']==source,'metadata')
                if tag=='q0':
                    v=plan['q0']
                    need([source,sha(blob),reg,m['ptx_sha256']]==[v[k] for k in ('source','image','reg','ptx')],'reference')
                else:need(source==plan['programs'][tag],'unit')
                print(tag,sha(blob),len(blob),reg,flush=True)
                record=diagnostics(blob,folder,reg,tag)
                snap[tag]=dict(reg=reg,nt=128 if tag!='fused' else 384,source=source,ptx=m['ptx_sha256'],
                      image=sha(blob),size=len(blob),proof=record)
                binaries[tag]=blob
    finally:os.environ['PATH']=old
    return dict(images=snap,device=False),binaries
def bind(f,o):
    raw=enc(o)+b'\n'
    if f.exists():need(f.read_bytes()==raw,'mismatch '+f.name)
    else:
        with f.open('xb') as h:h.write(raw)
    print(f.name,sha(raw))
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==2,'offline folder')
    d=s.schema()
    snap,_=build(Path(sys.argv[1]).resolve(strict=True),d)
    bind(HERE/'plan72.json',d)
    bind(HERE/'images72.json',snap)
