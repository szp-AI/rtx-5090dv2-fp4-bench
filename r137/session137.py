"""Foreground only. A real acquisition needs a completed local R131 run and an explicit start."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as now
import argparse,os,sys,ctypes as ct
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan137 as p,review137 as review,measure137
from base137 import HERE,ROOT,need,enc,sha,a,b,large,graph,sources,evidence
LOCK=HERE/'used137.lock'
def new(x):
    need(not x.is_symlink() and not x.exists() and x.parent.is_dir(),'path exists or missing parent')
def verify_local(folder,s,previous):
    raw=(folder/'screen137.json.gz').read_bytes()
    a.guard.verify(s,folder/'screen137.private','R137',[raw])
    doc=large.r.unpack(raw)
    return review.audit(doc,previous)
def preflight(x,stack):
    before=now()
    spec=p.verify()
    for k in ('compiler','reference','cupti','range_file'):setattr(x,k,getattr(x,k).resolve(strict=True))
    images,inputs,quiet,eng=a.s.prepare(x.compiler,x.reference,spec)
    need(set(images)==set(spec['arms']) and
         all(sha(raw)==spec['arms'][k]['image'] for k,raw in images.items()),'same modules')
    need(len(inputs)==9 and [sha(memoryview(y)) for ab,y,n in inputs]==spec['outputs'],'reference bytes')
    profiler=a.profiler(x,stack)
    need(set(profiler[2])=={'EATRW'} and profiler[2]['EATRW']>0,'counter configuration')
    print('Host ready',len(inputs),len(images),profiler[2],round((now()-before)/1e9,4),flush=True)
    return dict(spec=spec,images=images,inputs=inputs,quiet=quiet,eng=eng,profiler=profiler)
def start(x,data,scope,stamps,previous):
    new(x.device);new(LOCK)
    need(sources()==stamps and p.verify()==data['spec'],'program identity')
    scope.final()
    base=x.device
    base.mkdir()
    doc=dict(code=stamps,plan=sha(enc(data['spec'])),previous=previous,proof_capacity=previous['capacity'],
             host_sizes=data['profiler'][2],complete=False,rows=[],draws=[],groups=[])
    try:
        enrolled=measure137.acquire(data,doc,x.binding,LOCK)
        doc['complete']=True
        result=review.audit(doc,previous)
        need(sources()==stamps and enc(evidence(*x.prior,x.binding))==enc(previous),'predecessor drift')
        payload=large.pack(doc)
        large.write(base/'screen137.json.gz',payload)
        a.guard.link(enrolled,base/'screen137.private','R137',[payload])
        checked=verify_local(base,scope,previous)
        need(enc(result)==enc(checked),'saved result')
        scope.final()
    except BaseException as exc:
        doc.update(complete=False,error=type(exc).__name__)
        large.write(base/'incomplete137.json.gz',large.pack(doc))
        print('INCOMPLETE',len(doc['rows']),type(exc).__name__,flush=True)
        raise
    print('CHECKED',result['timing_usable'],result['words'],result['results']['qualified'],
          result['setup']['total_ns'],'No duration result',flush=True)
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('compiler','reference','cupti','range_file'):ap.add_argument(k,type=Path)
    z=ap.add_mutually_exclusive_group(required=True)
    z.add_argument('--prepare',action='store_true')
    z.add_argument('--device',type=Path)
    ap.add_argument('--binding',type=Path)
    ap.add_argument('--prior',nargs=2,type=Path)
    x=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and ct.sizeof(ct.c_void_p)==8,'Windows x64')
    if x.device:
        need(x.prior and x.binding and sys.stdin.isatty() and ROOT==HERE.parent/'release' and
             HERE.name=='serial137','original working folder and foreground')
        new(x.device);new(LOCK)
    else:need(not x.prior and not x.binding,'prepare mode')
    stamps=sources()
    with ExitStack() as stack:
        data=preflight(x,stack)
        if x.prepare:
            need(sources()==stamps,'source drift')
            print('CPU preparation complete. No measurement.')
            return
        scope=a.bind117.Scope(x.binding)
        prior=evidence(*x.prior,x.binding)
        print('READY. Enter GO only with the card idle and the normal load paused.',flush=True)
        if input()!='GO':return
        need(enc(prior)==enc(evidence(*x.prior,x.binding)),'prior evidence changed')
        start(x,data,scope,stamps,prior)
if __name__=='__main__':cli()
