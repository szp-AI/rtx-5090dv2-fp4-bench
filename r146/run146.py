"""One supervised R144 winner. Reuse both R115 locks and the fixed R107 reference decks."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as now,sleep
import argparse,ctypes as ct,gzip,os,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base146 import audit,b,z,r,t,f,p,need,sha,enc,previous,version,local
from driver146 import Driver
def prepare(compiler):
    start=now()
    images,refs,_,_=t.numeric.prepare(compiler.resolve(strict=True),t.plans()[97])
    need(len(images)==15 and len(refs)==16,'proof inputs')
    keep={k:images[k] for k in b.NAMES}
    need(all(sha(v)==p.plan()['arms'][k]['image'] for k,v in keep.items()),'image set')
    print('CPU compiled',len(keep),'images',round((now()-start)/1e9,3),flush=True)
    return keep
def session(doc,images,args,where,binding):
    import observer,clients,paired74
    quiet,eng=observer.dependencies()
    clients.snapshot(quiet);sleep(1.5)
    epoch=r.Epoch(binding,eng)
    with ExitStack() as monitor:
        pair=paired74.Readers(epoch.source,doc)
        watch=clients.install(observer)(monitor,doc,quiet,pair)
        pair.origin=watch.t0
        epoch.bind(watch)
        try:
            watch.ready()
            try:
                with ExitStack() as gpu:
                    try:
                        driver=Driver(gpu,watch,doc['selection']['profile'],images)
                        epoch.mark(False)
                        r.runner.reservation(where,doc)
                        v,proof=r.queue.segment(driver,doc['mode'],args,watch,watch.t0)
                        need(proof is None and driver.groups==v['units'],'all outputs')
                        doc.update(blocks=driver.blocks,launches=driver.launches,segment=v,packets=driver.packets)
                        epoch.mark(True)
                    finally:watch.guard(True);doc['final_check']=True
                need(doc['seen'],'active context')
            finally:watch.guard(True);doc['after_release']=True
        finally:doc['end_ns']=now()-watch.t0
    doc['identity']=epoch.finish()
    r.audit.counts.audit(doc['identity'],doc)
    return epoch.bound
def paths(folder,mode):
    return folder/(mode+'146.json.gz'),folder/(mode+'146.private')
def marker(where,mode):
    need(mode in ('pilot','duration'),'queue stage')
    return where/('R115-'+mode+'.lock')
def prior_lock(where,mode,key,selection,link):
    path=marker(where,mode)
    expected=enc(dict(mode=mode,series=key,selection=sha(enc(selection)),pilot=link))+b'\n'
    need(path.is_file() and not path.is_symlink() and path.read_bytes()==expected,'shared attempt')
def new(path):
    need(not path.is_symlink() and not path.exists() and path.parent.is_dir(),'new location')
def read(folder,where,plans,raw,mode,key,choice,scope,prior=None):
    path,sidecar=paths(folder,mode)
    need(not path.is_symlink() and path.is_file(),'saved record')
    blob=path.read_bytes()
    r.epoch117.verify(scope,sidecar,'R146/'+mode,[blob])
    prior_lock(where,mode,key,choice,prior['source'] if prior else None)
    report=audit.evaluate(blob,plans,raw,choice,key,prior)
    need(report['mode']==mode and report['kind']=='device' and path.read_bytes()==blob,'saved scope')
    return report
def run(x,ctx,mode,prior=None):
    plans,raw,where,choice,key,images=ctx
    path,sidecar=paths(x.device,mode)
    new(path);new(sidecar);new(marker(where,mode))
    engines,Reader=r.prior_runner.components(x.engine.resolve(strict=True),plans)
    jobs,books,logs=f.assemble(plans,raw,mode)
    args=jobs,engines,Reader,books
    doc=r.prior_runner.base(mode,key,choice,prior)
    doc.update(identity=None,packets=[])
    print('PREPARED',mode,len(jobs),choice['profile']['candidate'],flush=True)
    with path.open('xb') as out:
        try:
            bound=session(doc,images,args,where,x.binding)
            doc['complete']=True
            report=audit.check(doc,logs,choice,key,prior)
        except BaseException as err:
            doc.update(complete=False,reason=type(err).__name__)
            raise
        finally:
            blob=gzip.compress(enc(doc),compresslevel=3,mtime=0)
            out.write(blob);out.flush();os.fsync(out.fileno())
            print('SAVED',doc['complete'],len(doc['samples']) if 'samples' in doc else 0,flush=True)
    need(path.read_bytes()==blob,'durable copy')
    r.epoch117.link(bound,sidecar,'R146/'+mode,[blob])
    scope=r.bind117.Scope(x.binding)
    checked=read(x.device,where,plans,raw,mode,key,choice,scope,prior)
    scope.final()
    need(enc(checked)==enc(dict(report,source=sha(blob))),'independent reread')
    print('CHECKED',mode,checked['shots'],checked['ns'],checked['wall_TOPS'],checked['qualified'],
          checked['duration_pass'],checked['all_1800s'],flush=True)
    return checked
def cli():
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--prepare',action='store_true')
    action.add_argument('--device',type=Path)
    action.add_argument('--review',type=Path)
    parser.add_argument('--decks',type=Path,nargs=2)
    parser.add_argument('--prior',type=Path,nargs=2)
    for k in ('engine','local','pair','binding','compiler'):parser.add_argument('--'+k,type=Path)
    x=parser.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and ct.sizeof(ct.c_void_p)==8,'isolated Windows x64')
    key=version()
    if x.prepare:
        need(x.compiler and not any((x.decks,x.prior,x.binding,x.pair,x.engine,x.local)),'host compiler')
        prepare(x.compiler);need(version()==key,'source drift')
        return
    need(all((x.decks,x.prior,x.binding,x.local,x.pair)),'all original inputs')
    plans,raw=f.load_decks(x.decks)
    where=x.decks[0].resolve(strict=True).parent
    if x.review:
        need(not x.engine and not x.compiler and not x.review.is_symlink(),'review only')
        choice,receipt=previous(x)
        scope=r.bind117.Scope(x.binding)
        pilot=read(x.review,where,plans,raw,'pilot',key,choice,scope)
        long=None
        required=set(paths(x.review,'pilot'))
        if pilot['qualified'] is True:
            long=read(x.review,where,plans,raw,'duration',key,choice,scope,pilot)
            required.update(paths(x.review,'duration'))
        need(set(x.review.iterdir())==required and version()==key,'complete campaign')
        scope.final()
        print(enc(dict(selection=choice,commitments=receipt,pilot=pilot,duration=long)).decode())
        return
    need(x.compiler and x.engine and sys.stdin.isatty(),'foreground terminal and compiler')
    new(x.device)
    for mode in ('pilot','duration'):new(marker(where,mode))
    choice,receipt=previous(x)
    images=prepare(x.compiler)
    need(version()==key,'source drift')
    print('READY',choice['profile']['candidate'],'Supervised idle GPU only. Type GO for one pilot with conditional duration.',flush=True)
    if input()!='GO':return
    need(version()==key and enc(previous(x))==enc([choice,receipt]),'screen changes')
    new(x.device);x.device.mkdir()
    ctx=plans,raw,where,choice,key,images
    pilot=run(x,ctx,'pilot')
    if pilot['qualified'] is not True:
        print('No duration earned',flush=True)
        return
    need(version()==key and enc(previous(x))==enc([choice,receipt]),'changed source or evidence')
    path,sidecar=paths(x.device,'pilot')
    scope=r.bind117.Scope(x.binding)
    need(sha(path.read_bytes())==pilot['source'],'pilot bytes')
    r.epoch117.verify(scope,sidecar,'R146/pilot',[path.read_bytes()])
    prior_lock(where,'pilot',key,choice,None)
    scope.final()
    run(x,ctx,'duration',pilot)
    need(version()==key,'source drift')
if __name__=='__main__':cli()
