"""One held-out pilot and one fully charged interval. Includes R74 joint ordering and any selected R113 returns."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick,sleep
import os,sys,ctypes as c,argparse,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import route115 as r,audit115 as a,bridge115 as bridge
import fresh107 as f,driver107 as dr,run107 as prior_runner
from fresh107 import need,enc,sha,HERE,ROOT
import testbed70 as t,transfer70 as transfers
def reservation(where,doc):
    mode=doc['mode']
    need(mode in ('pilot','duration'),'scope')
    with (where/('R115-'+mode+'.lock')).open('xb') as fp:
        fp.write(enc(dict(mode=mode,series=doc['series'],selection=sha(enc(doc['selection'])),pilot=doc['pilot']))+b'\n')
def acquisition(doc,code,args,check,where):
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
                        chosen=doc['selection']['selected']
                        driver=bridge.Device(gpu,watch,chosen,code,check)
                        reservation(where,doc)
                        v,doc['prefix']=bridge.segment(driver,doc['mode'],args,watch,watch.t0)
                        need(driver.groups==v['units'],'completed groups')
                        doc.update(blocks=driver.blocks,launches=driver.launches,segment=v)
                    finally:watch.guard(True);doc['final_check']=True
                need(doc['seen'],'active device client')
            finally:watch.guard(True);doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
def perform(doc,code,path,host_dir,plans,raw,prior,desc,check,where):
    mode=doc['mode']
    engines,Reader=prior_runner.components(host_dir,plans)
    jobs,books,records=f.assemble(plans,raw,mode)
    args=jobs,engines,Reader,books
    print('PREPARED',mode,len(jobs),doc['series'],flush=True)
    with path.open('xb') as out:
        try:
            if mode=='rehearsal':
                when=tick()
                driver=bridge.Host(engines[0],desc,check,when)
                doc['segment'],doc['prefix']=bridge.segment(driver,mode,args,None,when)
            else:acquisition(doc,code,args,check,where)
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
    ap.add_argument('--library',type=Path)
    ap.add_argument('--label',choices=r.p.NEW)
    r.cli(ap)
    x=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolated mode')
    series=a.load()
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
        need(not x.cache and not x.engine and not x.library and not x.label,'audit arguments')
        report=a.evaluate(x.audit.read_bytes(),plans,raw,decision,series,prior)
        need(report['mode']==mode,'phase')
        print(enc(dict(checks=details,prior=prior,report=report) if x.emit else report).decode())
        return
    need(not x.emit and os.name=='nt' and c.sizeof(c.c_void_p)==8 and x.engine,'Windows engine')
    need((x.host is not None)==host==(x.cache is None),'acquisition arguments')
    dest=t.fresh(x.host or x.device)
    data=None if host else dr.load(x.cache,decision['selected']['executable'])
    need(x.label is None or host,'screen assigns the variant')
    desc=r.describe(x.label or 'tap6') if host else decision['selected']['prefix']
    need(desc is None or x.library is not None,'receiver binary required')
    check=r.checks.Consumer(x.library) if desc is not None else None
    where=x.a.resolve(strict=True).parent
    doc=prior_runner.base(mode,series,decision,prior)
    result=perform(doc,data,dest,x.engine.resolve(strict=True),plans,raw,prior,desc,check,where)
    after=a.evaluate(dest.read_bytes(),plans,raw,decision,series,prior)
    need(enc(after)==enc(dict(result,source=sha(dest.read_bytes()))),'saved review')
if __name__=='__main__':cli()
