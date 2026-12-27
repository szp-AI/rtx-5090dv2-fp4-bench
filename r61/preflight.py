"""Reproducible host checks for a one-wave FP4 trial. Does not launch CUDA."""
from pathlib import Path
import sys,os,json,re,argparse,ctypes as c
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from protocol import sha,prepared,plan,root,need,cpu,release
def compile_set(folder,arms):
    import screen60 as scr,single, audit
    only=scr.setup(folder)
    env=os.environ.get('PATH','')
    bins={}
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)):
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for tag,g in arms.items():
                text=(root/'q0.cu').read_bytes().decode('ascii') if tag=='q0' else single.small(*g['case'])
                need(sha(text.encode('ascii'))==g['source'],'generated source')
                m={}
                cub,log=only(lib,text,'-O3',record=m)
                need(sha(cub)==g['image'] and m['ptx_sha256']==g['ptx'],'image '+tag)
                need(int(re.search(r'(\d+) registers',log)[1])==g['reg'],'register count')
                for k in ('stack frame','spill loads','spill stores'):
                    need(int(re.search(r'(\d+) bytes '+k,log)[1])==0,'spill')
                bins[tag]=cub
    finally:os.environ['PATH']=env
    need(len(bins)==10,'compiled')
    return bins
def offline(folder,seeds=None):
    arms=prepared()
    import verify510
    if seeds is None:seeds=verify510.plan(8)
    for old in ['oracle.json','ref510.json']:
        need(not set(seeds)&set(json.loads((cpu/old).read_bytes())['seeds']),'reused R60 seed')
    doc,mat=verify510.prepare(folder,seeds)
    need(len(mat)==9 and all(v[1].nbytes==16711680 for v in mat),'count')
    ret=dict(arms=arms,inputs=doc,schedule=plan(arms,seeds),device_run=False)
    return ret,mat
def replay(files,source):
    full=json.loads(source.read_bytes())
    doc,mats=offline(files,full['inputs']['seeds'])
    need(full==doc,'input receipts or plan')
    return doc,mats
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('receipts',type=Path)
    p.add_argument('--compile',type=Path)
    a=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
    if a.receipts.exists():doc,_=replay(a.folder.resolve(),a.receipts)
    else:
        doc,_=offline(a.folder.resolve())
        with a.receipts.open('xb') as f:f.write((json.dumps(doc,sort_keys=True,indent=2)+'\n').encode('ascii'))
    print('CPU',sum(r['words'] for r in doc['inputs']['samples']),'words,',len(doc['schedule']),'batches',flush=True)
    if a.compile:print('Matched',len(compile_set(a.compile.resolve(strict=True),doc['arms'])),'offline images')
if __name__=='__main__':main()
