"""Rebuild both R69 controls and inspect the placement of clock and fence instructions."""
from pathlib import Path
import sys,subprocess,re,tempfile,os,ctypes as c
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scheme75 as p,flow67,image69,form67
from scheme75 import need,encoded,digest,HOME
def evidence(blob,folder,reg):
    info=flow67.disassemble(blob,folder)
    need([q['mma'] for q in info['loops']]==[256,16],'unroll')
    with tempfile.TemporaryDirectory() as target:
        f=Path(target)/'paired.cubin';f.write_bytes(blob)
        code=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=35).decode('ascii')
    ops={int(k,16):s.strip() for k,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',code)}
    fields=['SR_GLOBALTIMERLO','SR_CLOCKLO','SR_VIRTUALSMID','BAR.SYNC','STG.E.128','STG.E ']
    loc={f:[i for i,t in ops.items() if f in t] for f in fields}
    print('locations',[(f,len(v),v if len(v)<16 else []) for f,v in loc.items()],flush=True)
    lo=info['loops'][0]['start'];hi=info['loops'][1]['end']
    need(info['stores']==72 and len(loc[fields[-1]])==64,'stores')
    for s,n in zip(fields[:3],[2,2,4],strict=True):
        need(len(loc[s])==2*n and loc[s][n-1]<lo and loc[s][n]>hi,'timer position')
    spans=[]
    for j in (0,2):
        x=loc[fields[0]][j];y=loc[fields[0]][j+1]
        need(x<loc[fields[1]][j]<y<loc[fields[1]][j+1],'counter placement')
        span=[[i,op] for i,op in ops.items() if x<=i<=y]
        need(sum('BAR.SYNC' in q for _,q in span)==1 and
             not any('STG.' in q or 'LDG.' in q or 'OMMA.' in q for _,q in span),'counter bracket')
        spans.append(span)
    need(len(loc['BAR.SYNC']) in (2,3,4),'barriers')
    body=image69.marked_projection(info,reg)
    return dict(locations=loc,spans=spans,body=body,verified=flow67.verify(body),loops=info['loops'],stores=info['stores'])
def build(folder):
    old,expected=p.review69.controls()
    ref,control=image69.compile_all(folder,old)
    need(encoded(ref)==encoded(expected),'prior binaries')
    src=p.source();rec={}
    import screen60
    compiler=screen60.setup(folder)
    env=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)):
            nv=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            blob,log=compiler(nv,src,'-O3',record=rec)
    finally:os.environ['PATH']=env
    def number(k):return int(re.search(r'(\d+) '+k,log)[1])
    reg=number('registers')
    print('resource',reg,digest(blob),flush=True)
    need(0<reg<=168 and not any(number('bytes '+t) for t in ('stack frame','spill stores','spill loads')),'resources')
    need(digest(blob)==rec['cubin_sha256'] and digest(src.encode('ascii'))==rec['unit_sha256'],'image')
    proof=evidence(blob,folder,reg)
    chosen=('q0','dynamic')
    bins={k:control[k] for k in chosen}
    meta={k:ref['images'][k] for k in chosen}
    meta['paired']=dict(reg=reg,nt=128,source=rec['unit_sha256'],image=digest(blob),ptx=rec['ptx_sha256'],bytes=len(blob))
    bins['paired']=blob
    return dict(images=meta,proof=proof,device_run=False),bins
if __name__=='__main__':
    need(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,'compiler path')
    q=p.protocol()
    out,bins=build(Path(sys.argv[1]).resolve(strict=True))
    print('plan',form67.bind(HOME/'plan75.json',q))
    print('images',form67.bind(HOME/'images75.json',out))
