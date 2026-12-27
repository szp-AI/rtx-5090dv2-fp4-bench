"""Rebuild only the two measured DV2-Next families and their full-word checker.
Offline NVRTC compiler only. No CUDA driver calls. No miner or pool activity.
"""
from pathlib import Path
import hashlib,sys,ctypes,os,json
base=Path(__file__).resolve().parent
prev=base.parent/'DV2-Next'
helpers=base.parent/'DV2-Run'
def sha(b):return hashlib.sha256(b).hexdigest()
def need(q,s):
    if not q:raise RuntimeError(s)
def build(folder,write):
    need(sys.flags.isolated and sys.dont_write_bytecode,'use -I -B')
    ref=(base/'pair_refs.json').read_bytes()
    need(sha(ref)=='f49a16f7744c5471a9468a296da0af28a4c370377836bfe8a30fded8184e60f1','refs')
    spec=json.loads(ref)
    build=(prev/'build2.json').read_bytes()
    need(sha(build)=='b38426da54e1fbd5636ab1b76318562dc2afcd539207b78da2ce4453d9e6877b','build2')
    records=json.loads(build)
    need(all(sha((prev/n).read_bytes())==h for n,h in records['files'].items()),'source')
    need(sha((helpers/'compile_nvrtc.py').read_bytes())==records['helper'],'NVRTC wrapper')
    checker=(base/'all_words.cu').read_bytes()
    need(sha(checker)=='a38379365e0f4efa027d8a34795b4de5fef2f7d7fa47e862843314b07a740778','comparator')
    for name in ['nvrtc64_130_0.dll','nvrtc-builtins64_132.dll']:
        need(sha((folder/name).read_bytes())==records['tools'][name],'toolchain '+name)
    sys.path[:0]=[str(prev),str(helpers)]
    from prepare import render
    from compile_nvrtc import compile_only
    imgs={}; seen=set()
    os.environ['PATH']=str(folder)+os.pathsep+os.environ['PATH']
    with os.add_dll_directory(str(folder)):
        lib=ctypes.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
        for kind in ['integer','sparse']:
            for name,expected in spec['images'][kind].items():
                src,m=render(name)
                blob,_=compile_only(lib,src,'-O3',record=m)
                rec=records['records'][name]
                need(sha(blob)==expected==rec['cubin_sha256'] and
                  all(m[key]==rec[key] for key in ['unit_sha256','ptx_sha256']),'image '+name)
                imgs[prev/'bin'/(name+'.cubin')]=blob
                seen.add(expected)
        need(len(seen)==14,'uniqueness')
        blob,_=compile_only(lib,checker.decode('ascii').replace(chr(13)+chr(10),chr(10)),'-O3',record={})
        need(sha(blob)==spec['checker'],'checker image '+sha(blob))
        imgs[base/'all_words.cubin']=blob
    if write:
        need(not any(p.exists() and p.read_bytes()!=b for p,b in imgs.items()),'conflicting files')
        for path,blob in imgs.items():
            path.parent.mkdir(exist_ok=True)
            if not path.exists():
                with path.open('xb') as f:f.write(blob)
            need(path.read_bytes()==blob,'write')
    print('15/15 kernel and checker images reproduced. Saved:',write)
if __name__=='__main__':
    need(len(sys.argv)==2 or len(sys.argv)==3 and sys.argv[2]=='--save','TOOL_DIR [--save]')
    build(Path(sys.argv[1]).resolve(strict=True),'--save' in sys.argv)
