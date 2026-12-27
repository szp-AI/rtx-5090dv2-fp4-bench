"""Offline NVRTC 13.2. Only uses the local, previously pinned compiler and disassembler."""
from pathlib import Path
import os,sys,tempfile,subprocess,ctypes,re,json,hashlib
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'DV2-Next'
RUN=HERE.parent/'DV2-Run'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def need(v,w):
    if not v:raise ValueError(w)
need(sha(OLD/'prepare.py')=='d89137cf5c61a65427b8a4c7496c051ae1e2a945562287d28c2283bfb9421116','compiler tools')
sys.path[:0]=[str(OLD),str(RUN)]
from prepare import TOOLS,HELPER,analyze,digest
need(sha(RUN/'compile_nvrtc.py')==HELPER,'NVRTC wrapper')
from compile_nvrtc import compile_only
def build(d):
    d=d.resolve(strict=True)
    need(all(sha(d/k)==v for k,v in TOOLS.items()),'compiler mismatch')
    os.environ['PATH']=str(d)+os.pathsep+os.environ['PATH']
    with os.add_dll_directory(str(d)),tempfile.TemporaryDirectory(dir=HERE) as t:
        dll=ctypes.CDLL(str(d/'nvrtc64_130_0.dll'))
        records={}
        for kind in ['int8','fp4','fp4','int8']:
            code='#define SPARSE '+str(int(kind=='fp4'))+'\n'+(HERE/'locality.cu').read_text('ascii')
            record={}
            blob,log=compile_only(dll,code,'-O3',record=record)
            if kind in records:
                need(all(record[tag]==records[kind][tag] for tag in ['ptx_sha256','cubin_sha256','unit_sha256']),'unstable')
                records[kind]['rebuild']=True
                continue
            fn=Path(t)/(kind+'.cubin')
            fn.write_bytes(blob)
            sas=subprocess.run([str(d/'cuobjdump.exe'),'--dump-sass',str(fn)],cwd=t,
                    check=True,capture_output=True,timeout=15).stdout.decode('ascii','ignore')
            record.update(analyze(sas))
            def get(tag):
                found=re.search(r'(\d+)\s+'+tag,log)
                need(found,log)
                return int(found[1])
            record.update(registers=get('registers'),spills=get('bytes spill stores'),
                          loads=get('bytes spill loads'),stack=get('bytes stack frame'))
            ops=record['opsites']
            mma='OMMA' if kind=='fp4' else 'IMMA'
            print(kind,record['registers'],record['spills'],record['loads'],record['stack'],
                    {k:v for k,v in ops.items() if 'MMA' in k or 'BAR' in k or 'SYNC' in k})
            need(ops.get(mma)==32 and not ops.get('BAR') and 
              not any(record[tag] for tag in ['spills','loads','stack']),'SASS')
            records[kind]=record
            target=HERE/f'{kind}.cubin'
            if target.exists():need(sha(target)==digest(blob),'old image')
            else:
                with target.open('xb') as w:w.write(blob)
    return dict(scope='SM120a offline compilation only',source=sha(HERE/'locality.cu'),tools=TOOLS,records=records)
if __name__=='__main__':
    res=build(Path(sys.argv[1]))
    with (HERE/'images.json').open('x') as f:json.dump(res,f,indent=1)

