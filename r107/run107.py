"""A fresh held-out pilot followed by a fully charged uninterrupted 1800 s interval."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick,sleep
import os,sys,ctypes as c,argparse,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import fresh107 as f,route107 as r,audit107 as a,driver107 as dr,run74 as streaming
from fresh107 import need,enc,sha,HERE,ROOT
import testbed70 as t,transfer70 as transfers
def acquisition(doc,code,args):
    import observer,clients,paired74
    quiet,eng=observer.dependencies()
    clients.snapshot(quiet);sleep(1.5)
    with ExitStack() as stack:
        pair=paired74.Readers(eng,doc)
        watch=clients.install(observer)(stack,doc,quiet,pair)
        pair.origin=watch.t0
        try:
            watch.ready()
            try:
                with ExitStack() as gpu:
                    try:
                        driver=dr.Driver(gpu,watch,doc['selection']['selected'],code)
                        v=streaming.execute(doc['mode'],'late',driver,*args,watch,watch.t0)
                        need(driver.groups==v['units'],'completed groups')
                        doc.update(blocks=driver.blocks,launches=driver.launches,segment=v)
                    finally:watch.guard(True);doc['final_check']=True
                need(doc['seen'],'active device client')
            finally:watch.guard(True);doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
def components(folder,plans):
    t.checkplan()
    _,Reader,_,_=t.host_engine(folder)
    import engine
    engines=[engine.Engine(q['nonce'],engine.weights(q['seed'])) for q in plans]
    need(all(engine.negative(z,engine.Slot())==13 for z in engines),'verification faults')
    return engines,Reader
def base(mode,series,decision,prior):
    host=mode=='rehearsal'
    return dict(mode=mode,kind='host' if host else 'device',tag='late',negative=26,series=series,
        selection=decision,pilot=None if prior is None else prior['source'],complete=False,blocks=0,launches=0)
def perform(doc,code,path,host_dir,plans,raw,prior):
    mode=doc['mode']
    engines,Reader=components(host_dir,plans)
    jobs,books,records=f.assemble(plans,raw,mode)
    args=jobs,engines,Reader,books
    print('PREPARED',mode,len(jobs),doc['series'],flush=True)
    with path.open('xb') as out:
        try:
            if mode=='rehearsal':
                driver=transfers.Host(engines[0])
                doc['segment']=streaming.execute(mode,'late',driver,*args,None,tick())
            else:acquisition(doc,code,args)
            doc['complete']=True
            report=a.check(doc,records,doc['selection'],doc['series'],prior)
            print('VERIFIED',report['shots'],report['ns'],report.get('wall_TOPS'),
               report['qualified'],report['duration_pass'],report['all_1800s'],flush=True)
        except BaseException as exc:
            doc.update(reason=type(exc).__name__,complete=False)
            raise
        finally:
            out.write(gzip.compress(enc(doc),compresslevel=3,mtime=0))
            print('SAVED',doc['complete'],len(doc.get('samples',[])),flush=True)
    return report
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('a',type=Path);ap.add_argument('b',type=Path)
    choice=ap.add_mutually_exclusive_group(required=True)
    choice.add_argument('--host',type=Path)
    choice.add_argument('--device',type=Path)
    choice.add_argument('--audit',type=Path)
    ap.add_argument('--engine',type=Path);ap.add_argument('--cache',type=Path)
    ap.add_argument('--pilot',type=Path);ap.add_argument('--emit',action='store_true')
    r.cli(ap)
    x=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolated mode')
    series=a.load_policy()
    plans,raw=f.load_decks([x.a,x.b])
    sources=r.sources(x)
    decision,details=r.assess(sources) if sources else (None,None)
    if decision is not None:need(decision['selected'] is not None,'no eligible screen')
    host=decision is None
    prior=None
    if x.pilot:
        need(not host,'pilot needs screen')
        prior=a.evaluate(x.pilot.read_bytes(),plans,raw,decision,series)
        need(prior['mode']=='pilot' and prior['qualified'] is True,'pilot below threshold or incomplete')
    mode='rehearsal' if host else 'duration' if prior else 'pilot'
    if x.audit:
        need(not x.cache and not x.engine,'audit arguments')
        report=a.evaluate(x.audit.read_bytes(),plans,raw,decision,series,prior)
        need(report['mode']==mode,'phase')
        print(enc(dict(checks=details,prior=prior,report=report) if x.emit else report).decode())
        return
    need(not x.emit and os.name=='nt' and c.sizeof(c.c_void_p)==8 and x.engine,'Windows engine')
    need((x.host is not None)==host==(x.cache is None),'acquisition arguments')
    dest=t.fresh(x.host or x.device)
    data=None if host else dr.load(x.cache,decision['selected']['executable'])
    doc=base(mode,series,decision,prior)
    result=perform(doc,data,dest,x.engine.resolve(strict=True),plans,raw,prior)
    after=a.evaluate(dest.read_bytes(),plans,raw,decision,series,prior)
    need(enc(after)==enc(dict(result,source=sha(dest.read_bytes()))),'saved review')
if __name__=='__main__':cli()
