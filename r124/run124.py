"""A single foreground pilot and, only if it qualifies, one independent duration run."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick,sleep
import argparse,sys,os,ctypes as c,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit124 as audit,queue124 as queue
from parents124 import need,sha,enc,g,f,prior_runner,dr,t,runner,bind117,epoch117
class Epoch(epoch117.Epoch):
    def mark(self,last):
        w=self.watch
        need(type(last) is bool and not self.ended and len(w.doc['samples'])>=12 and
            not w.doc['final_check'] and not w.doc['after_release'],'context interval')
        segment=w.doc.get('segment')
        need(self.bound.passes==int(last) and (segment is not None)==last and
            (not last or 0<len(segment['rows'])==segment['units']),'context boundary')
        self.bound.current(w)
        if last:self.ended=True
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
                        driver=queue.Device(gpu,watch,chosen,code,check)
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
def sidecar(path):return path.with_name(path.name+'.private')
def verify_link(scope,path,mode):
    epoch117.verify(scope,sidecar(path),'R124/'+mode,[path.read_bytes()])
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
        epoch117.link(bound,sidecar(path),'R124/'+mode,[blob])
        verify_link(scope,path,mode)
    after=audit.evaluate(blob,plans,raw,selection,series,sources,prior)
    need(enc(after)==enc(dict(report,source=sha(blob))),'saved review')
    return after
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('a',type=Path);ap.add_argument('b',type=Path)
    action=ap.add_mutually_exclusive_group(required=True)
    action.add_argument('--host',type=Path)
    action.add_argument('--device',type=Path)
    action.add_argument('--audit',type=Path)
    for k in ('engine','cache','pilot','library','binding','evidence','duration'):
        ap.add_argument('--'+k,type=Path)
    ap.add_argument('--emit',action='store_true')
    ap.add_argument('--label',choices=g.p.NEW)
    g.cli(ap)
    x=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolated command')
    series=audit.load()
    plans,raw=f.load_decks([x.a,x.b])
    scope=bind117.Scope(x.binding) if x.binding else None
    decision,details,sources=audit.screens(x.evidence,g.sources(x),scope)
    host=decision is None
    need(not x.duration or x.device and not x.pilot,'one paired session')
    if not host and decision['selected'] is None:
        need(x.device and not x.audit and not x.host,'no valid selection')
        print('NO PROMOTION. No CUDA call or pilot reservation.',flush=True)
        return
    prior=None
    if x.pilot:
        need(not host,'pilot without screen')
        prior=audit.evaluate(x.pilot.read_bytes(),plans,raw,decision,series,sources)
        need(prior['mode']=='pilot' and prior['qualified'] is True,'failed pilot')
        if scope:verify_link(scope,x.pilot,'pilot')
    mode='rehearsal' if host else 'duration' if prior else 'pilot'
    if x.audit:
        need(not x.cache and not x.library and not x.engine and not x.label,'offline arguments')
        result=audit.evaluate(x.audit.read_bytes(),plans,raw,decision,series,sources,prior)
        need(result['mode']==mode,'mode')
        if scope and not host:verify_link(scope,x.audit,mode)
        print(enc(dict(checks=details,prior=prior,report=result) if x.emit else result).decode())
        return
    need(not x.emit and os.name=='nt' and c.sizeof(c.c_void_p)==8 and x.engine,'Windows x64 engine')
    need((x.host is not None)==host==(x.cache is None)==(scope is None),'acquisition mode')
    path=t.fresh(x.host or x.device)
    longpath=t.fresh(x.duration) if x.duration else None
    need(path!=longpath and (x.label is None or host),'separate files and fixed selection')
    code=None if host else dr.load(x.cache,decision['selected']['executable'])
    desc=g.describe(x.label or 'tap6') if host else decision['selected']['prefix']
    need(desc is None or x.library is not None,'reader')
    check=g.checks.Consumer(x.library) if desc is not None else None
    ctx=plans,raw,series,decision,sources,scope,code,desc,check
    result=perform(x,ctx,mode,path,prior)
    if longpath and result['qualified'] is True:
        need(audit.load()==series,'policy changed')
        verify_link(scope,path,'pilot')
        selected,_,receipts=audit.screens(x.evidence,g.sources(x),scope)
        need(enc(selected)==enc(decision) and enc(receipts)==enc(sources),'screen records changed')
        perform(x,ctx,'duration',longpath,result)
if __name__=='__main__':cli()
