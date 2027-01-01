"""One primary winner. R124 host, eligibility and scoring, plus a corrected initial byte."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick,sleep
import sys,argparse,ctypes as c,os,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import queue147
from base147 import need,sha,enc,g,f,audit,r,gather,version,new,prior_lock,reservation,extra_clock
from run124 import Epoch,queue,runner,prior_runner,dr,t,bind117,epoch117,sidecar
def acquire(doc,code,args,check,where,binding):
    import observer,clients,paired74
    quiet,eng=observer.dependencies()
    clients.snapshot(quiet);sleep(1.5)
    frame=Epoch(binding,eng)
    with ExitStack() as stack:
        pair=paired74.Readers(frame.source,doc)
        watch=clients.install(observer)(stack,doc,quiet,pair)
        pair.origin=watch.t0
        frame.bind(watch)
        try:
            watch.ready()
            try:
                with ExitStack() as gpu:
                    try:
                        chosen=doc['selection']['selected']
                        driver=queue147.Device(gpu,watch,chosen,code,check)
                        frame.mark(False)
                        runner.reservation(where,doc)
                        v,doc['prefix']=queue.segment(driver,doc['mode'],args,watch,watch.t0)
                        need(driver.groups==v['units'],'completed groups')
                        doc.update(blocks=driver.blocks,launches=driver.launches,segment=v)
                        frame.mark(True)
                    finally:watch.guard(True);doc['final_check']=True
                need(doc['seen'],'active compute context')
            finally:watch.guard(True);doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
    doc['identity']=frame.finish()
    audit.counts.audit(doc['identity'],doc)
    return frame.bound
def verify_link(scope,path,mode):
    epoch117.verify(scope,sidecar(path),'R147/'+mode,[path.read_bytes()])
def perform(x,ctx,mode,path,prior):
    host=mode=='rehearsal'
    plans,raw,series,selection,sources,scope,code,desc,check=ctx
    doc=prior_runner.base(mode,series,selection,prior)
    doc.update(identity=None,screen_records=sources)
    where=x.a.resolve(strict=True).parent
    if not host:
        need(not (where/('R115-'+mode+'.lock')).exists() and not sidecar(path).exists(),'already attempted')
    engines,Reader=prior_runner.components(x.engine.resolve(strict=True),plans)
    jobs,books,records=f.assemble(plans,raw,mode)
    args=jobs,engines,Reader,books
    print('PREPARED',mode,len(jobs),series,flush=True)
    with path.open('xb') as out:
        try:
            if host:
                now=tick()
                driver=queue.Host(engines[0],desc,check,now)
                doc['segment'],doc['prefix']=queue.segment(driver,mode,args,None,now)
            else:
                bound=acquire(doc,code,args,check,where,x.binding)
            doc['complete']=True
            report=audit.check(doc,records,selection,series,sources,prior)
            if not host:extra_clock(doc)
            print('CHECKS',report['shots'],report['ns'],report.get('wall_TOPS'),
                  report['qualified'],report['duration_pass'],report['all_1800s'],flush=True)
        except BaseException as err:
            doc.update(complete=False,reason=type(err).__name__)
            raise
        finally:
            blob=gzip.compress(enc(doc),compresslevel=3,mtime=0)
            out.write(blob);out.flush();os.fsync(out.fileno())
            print('SAVED',doc['complete'],len(doc.get('samples',[])),flush=True)
    need(path.read_bytes()==blob,'durable copy')
    if not host:
        epoch117.link(bound,sidecar(path),'R147/'+mode,[blob])
        verify_link(scope,path,mode)
    after=audit.evaluate(blob,plans,raw,selection,series,sources,prior)
    need(enc(after)==enc(dict(report,source=sha(blob))),'saved review')
    return after
def path(folder,mode):
    return folder/(mode+'147.json.gz')
def read(folder,ctx,where,mode,prior=None):
    plans,raw,key,decision,locked,scope=ctx[:6]
    file=path(folder,mode)
    need(file.is_file() and not file.is_symlink(),'primary record')
    data=file.read_bytes()
    verify_link(scope,file,mode)
    prior_lock(where,mode,key,decision,prior['source'] if prior else None)
    result=audit.evaluate(data,plans,raw,decision,key,locked,prior)
    clocks=extra_clock(json.loads(gzip.decompress(data)))
    need(result['mode']==mode and result['kind']=='device' and file.read_bytes()==data,'saved campaign')
    return result,clocks
def prepare(x,plans):
    prior_runner.components(x.engine.resolve(strict=True),plans)
    check=g.checks.Consumer(x.library)
    programs=g.r.supported()
    keys=set()
    for v in programs:
        image=dr.load(x.cache,v)
        keys.add(sha(image))
    need(len(keys)==20,'kernel cache')
    print('CPU prepared',len(programs),'launch plans,',len(keys),'images, both reference decks',flush=True)
    return check
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('a',type=Path);ap.add_argument('b',type=Path)
    action=ap.add_mutually_exclusive_group(required=True)
    action.add_argument('--prepare',action='store_true')
    action.add_argument('--device',type=Path)
    action.add_argument('--review',type=Path)
    ap.add_argument('--prior',type=Path,nargs=2)
    for k in ('local','binding','library','engine','cache'):ap.add_argument('--'+k,type=Path)
    x=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'isolated Windows x64')
    queue147.verify()
    key=version()
    plans,raw=f.load_decks([x.a,x.b])
    where=x.a.resolve(strict=True).parent
    components=x.engine,x.cache,x.library
    if x.prepare:
        need(all(components) and not any((x.local,x.prior,x.binding)),'host preparation')
        prepare(x,plans);need(key==version(),'source drift')
        return
    need(x.prior and x.binding,'original evidence')
    admission=gather(x)
    if admission is None:
        need(x.device and not x.review,'no promotion')
        print('No qualifying primary candidate. No device launch or pilot lock.',flush=True)
        return
    decision,details,locked=admission
    scope=bind117.Scope(x.binding)
    common=plans,raw,key,decision,locked,scope
    if x.review:
        need(not any(components) and not x.review.is_symlink(),'review only')
        pilot,times=read(x.review,common,where,'pilot')
        long=duration=None
        paths={path(x.review,'pilot')}
        if pilot['qualified'] is True:
            long,duration=read(x.review,common,where,'duration',pilot)
            paths.add(path(x.review,'duration'))
        need(set(x.review.iterdir())==paths|{sidecar(v) for v in paths} and key==version(),'campaign contents')
        scope.final()
        print(enc(dict(checks=details,decision=decision,links=locked,pilot=pilot,duration=long,clocks=[times,duration])).decode())
        return
    need(all(components) and sys.stdin.isatty(),'foreground compiler inputs')
    new(x.device)
    for mode in ('pilot','duration'):new(reservation(where,mode))
    entry=decision['selected']
    code=dr.load(x.cache,entry['executable'])
    desc=entry['prefix']
    check=g.checks.Consumer(x.library) if desc is not None else None
    prior_runner.components(x.engine.resolve(strict=True),plans)
    print('READY',entry['rank'][3:],'Type GO for a supervised pilot and conditional duration on the idle GPU.',flush=True)
    if input()!='GO':return
    need(key==version() and enc(gather(x))==enc(admission),'changed inputs')
    new(x.device);x.device.mkdir()
    ctx=common+(code,desc,check)
    pilot=perform(x,ctx,'pilot',path(x.device,'pilot'),None)
    scope.final()
    if pilot['qualified'] is not True:
        print('No duration earned',flush=True)
        return
    actual,_=read(x.device,common,where,'pilot')
    need(enc(actual)==enc(pilot) and key==version() and enc(gather(x))==enc(admission),'changed screen or pilot')
    perform(x,ctx,'duration',path(x.device,'duration'),pilot)
    scope.final()
    need(key==version(),'finished with unchanged sources')
if __name__=='__main__':cli()
