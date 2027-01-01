"""Single foreground session. Recheck all references, then wait for local operator input before acquisition."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick
import sys,os,gzip,ctypes as c,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
import parents130 as h,plan130 as plan,core130 as core,review130 as r
from parents130 import need,enc
def pack(doc):return gzip.compress(enc(doc),compresslevel=3,mtime=0)
def write(path,blob):
    with path.open('xb') as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    need(path.read_bytes()==blob,'record readback')
def check_gates(k):
    if k=='trial':
        lock=h.schedule.HERE/'used101.lock'
        need(not lock.exists() and not lock.is_symlink(),'prior draw')
def run(data,k,base,binding,known):
    check_gates(k)
    raw=capacity=None
    if k!='basis':
        for j in r.ORDER[k]:r.same(data['scope'],base,j,known[j])
        raw=known['basis'][0]
        capacity=r.unpack(raw)['device_capacity']
    doc=core.blank(data,k,raw,capacity)
    dest,extra,lock=r.paths(base,k)
    for path in (dest,extra,lock):need(not path.exists() and not path.is_symlink(),'new output')
    print('ENTER',k,flush=True)
    started=tick()
    paths=[dest,extra]
    try:
        stats,board,enrolled=core.acquire(data,k,doc,binding)
        doc['complete']=True
        blob=pack(doc)
        meta=pack(r.make(k,blob,stats,board,known))
        pair=[blob,meta]
        report=r.review(k,pair,known)
        for path,v in zip(paths,pair,strict=True):write(path,v)
        r.link(enrolled,base,k,pair)
        r.same(data['scope'],base,k,pair)
        known[k]=pair
        print('CHECKED',enc(r.summary(k,report)).decode(),round((tick()-started)/1e9,3),flush=True)
        return report
    except BaseException as exc:
        doc.update(complete=False,exception_type=type(exc).__name__)
        write(base/('incomplete'+str(k)+'.json.gz'),pack(doc))
        print('INCOMPLETE',k,len(doc.get('rows',[])),type(exc).__name__,flush=True)
        raise
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('compiler','reference','cupti','range_file'):ap.add_argument(k,type=Path)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare',action='store_true')
    mode.add_argument('--device',type=Path)
    ap.add_argument('--binding',type=Path)
    ap.add_argument('--reuse-proofs',type=Path)
    ap.add_argument('--proofs-only',action='store_true')
    a=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'isolated Windows x64')
    need(not a.reuse_proofs or a.device and not a.proofs_only,'reuse with trial only')
    stages=list(r.ORDER)[:2 if a.proofs_only else 3]
    if a.device:
        need(a.binding and not a.device.is_symlink() and not a.device.exists() and a.device.parent.is_dir() and
             sys.stdin.isatty(),'foreground, private binding and fresh directory')
        for k in stages:check_gates(k)
    before=r.programs()
    with ExitStack() as stack:
        t=tick()
        data=plan.preflight(a,stack)
        if a.binding:
            data['scope']=h.paired.epoch.Scope(a.binding)
            data['scope'].final()
        print('HOST',len(data['images']),[len(data['rows'][k][0]) for k in stages[:2]],data['profiler'][2],
            round((tick()-t)/1e9,3),flush=True)
        need(before==r.programs(),'source drift')
        if a.prepare:
            print('CPU preparation complete. No acquisition.',flush=True)
            return
        base=a.device.resolve()
        base.mkdir()
        known={}
        if a.reuse_proofs:
            existing,_=r.audit(a.reuse_proofs,data['scope'],True)
            for k,pair in existing.items():
                for path,blob in zip(r.paths(base,k)[:2],pair,strict=True):write(path,blob)
                r.link(data['scope'],base,k,pair)
                known[k]=pair
        print('READY. Only after normal pause and idle checks enter GO. Any other input exits.',flush=True)
        if input()!='GO':return
        h.check()
        need(h.location()==h.CASES and before==r.programs(),'source drift')
        data['scope'].final()
        for stage in stages:
            if stage not in known:run(data,stage,base,a.binding,known)
        need(before==r.programs(),'source drift')
        stored,results=r.audit(base,data['scope'],a.proofs_only)
        need(stored==known and list(results)==stages,'postflight')
        print('DONE',stages,flush=True)
if __name__=='__main__':cli()
