"""Single foreground session. Recheck all references, then wait for local operator input before acquisition."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick
import sys,os,gzip,ctypes as c,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
import inputs118 as h,core118 as core,review118 as r
from inputs118 import need,enc,digest
def pack(doc):return gzip.compress(enc(doc),compresslevel=3,mtime=0)
def write(path,blob):
    with path.open('xb') as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    need(path.read_bytes()==blob,'record readback')
def check_gates(k):
    if k in (106,113):
        runner,_=h.screens()[k]
        need(not (runner.p.HERE/('used'+str(k)+'.lock')).exists(),'prior draw')
def run(data,k,base,binding,known):
    check_gates(k)
    raw=capacity=None
    if k!=105:
        for j in r.ORDER[k]:r.same(data['scope'],base,j,known[j])
        raw=known[105][0]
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
def preflight(a,stack,stages):
    start=tick()
    data=h.prepare_paths(a)
    q,original,e,v=data['proofs']
    for k,(runner,_) in h.screens().items():
        need(digest(enc(data['profiles'][k]))==runner.p.manifest()['plan'],'score plan')
    h.p.manifest(q)
    data['prefixes']=h.t.buf.references(data['inputs']) if 113 in stages else None
    data['profiler']=h.profiler(a,stack)
    primary=h.proof.verify_cpu(q,original)
    extra=h.proof.verify_cpu(dict(cases=e['rows']),v)
    need(primary==6446530560 and extra==2235187200,'reference words')
    print('HOST',primary,extra,'prefixes',len(data['prefixes'] or {}),'plans',data['profiler'][2],
        round((tick()-start)/1e9,3),flush=True)
    return data
def restore(base,origin,k,scope,known):
    pair=[f.read_bytes() for f in r.paths(origin,k)[:2]]
    r.same(scope,origin,k,pair)
    report=r.review(k,pair,known)
    for out,part in zip(r.paths(base,k)[:2],pair,strict=True):write(out,part)
    r.link(scope,base,k,pair)
    known[k]=pair
    return report
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('compiler','reference','cupti','range_file'):ap.add_argument(k,type=Path)
    z=ap.add_mutually_exclusive_group(required=True)
    z.add_argument('--prepare',action='store_true')
    z.add_argument('--device',type=Path)
    ap.add_argument('--binding',type=Path)
    ap.add_argument('--reuse-proofs',type=Path)
    ap.add_argument('--profiles',choices=['both','106','113','none'],default='both')
    a=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'Windows x64, isolated')
    need((a.device is None)==a.prepare and (not a.prepare or not a.reuse_proofs),'mode')
    stages=[105,116]+[i for i in (106,113) if a.profiles in ('both',str(i))]
    if a.device:
        need(a.binding is not None and not a.device.is_symlink() and not a.device.exists()
            and a.device.parent.is_dir() and sys.stdin.isatty(),'foreground, private binding and fresh directory')
        for k in stages:check_gates(k)
    before=r.programs()
    with ExitStack() as stack:
        data=preflight(a,stack,stages)
        if a.binding:
            data['scope']=h.bind117.Scope(a.binding)
            data['scope'].final()
        if a.prepare:
            print('Finished CPU preparation. No measurement.',flush=True)
            return
        base=a.device.resolve()
        base.mkdir()
        known={}
        if a.reuse_proofs:
            for k in (105,116):restore(base,a.reuse_proofs,k,data['scope'],known)
        print('READY. Only after a supervised normal pause and idle checks enter GO. Any other input exits.',flush=True)
        if input()!='GO':return
        need(before==r.programs(),'source drift')
        for n in h.LOCKS:h.pin(n)
        data['scope'].final()
        for k in stages:
            if k in known:continue
            report=run(data,k,base,a.binding,known)
            if k==106 and report['policy']['results']['candidates']:
                print('First screen passed. Preserve time for the joint pilot.',flush=True)
                break
        need(before==r.programs(),'source drift')
        need(set(r.audit(base,data['scope']))==set(known),'postflight')
        print('DONE',list(known),flush=True)
if __name__=='__main__':cli()
