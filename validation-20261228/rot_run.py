"""One manually started holdout for a single, previously nominated pilot winner.
Default, --audit and --host do not obtain a device context. Never stops a miner.
"""
import sys,argparse
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns
sys.path.insert(0,str(Path(__file__).resolve().parent))
import rot_trial as t
from rot_trial import screen,deck,bp,order,sections,signal,NS,need,encode,read,sha
from stream_protocol import save
import pdh_spacing,precheck,fp_route

def replay(mode,pilot,key,folder):
    need(not (folder/'partial.json.gz').exists(),'interrupted holdout')
    link=t.nomination(mode,pilot,key)
    raw=(folder/'observed.json.gz').read_bytes()
    scope=read(folder/'scope.json.gz')
    bp.cs.confirm(key,encode(scope),bp.STAGE,(folder/'scope.local').read_bytes())
    result=t.review(raw,scope,link)
    need(encode(result)==(folder/'summary.json').read_bytes(),'holdout summary')
    return result

def drive(app,device,p,d,watch,task):
    app.capacity(d['arms'],d['device_capacity'])
    trace=[]
    last=app.validate_new(d,0)
    for i,row in enumerate(order.samples(p['prior']['family'],p['prior']['pick'])):
        now=perf_counter_ns()-watch.t0
        need(now<p['stop_before_seconds']*NS,'launch ceiling')
        need(now-d['samples'][-1]['start_ns']<=NS,'lost meter')
        result=t.transfer.batch(sections.fp_batch,device,task,i,row,trace)
        d['rows'].append(result)
        need(result['include_start']<p['stop_before_seconds']*NS,'start ceiling')
        t.row_check(result,row)
        last=app.validate_new(d,last)
        need(perf_counter_ns()-watch.t0<p['max_seconds']*NS,'end ceiling')
    need(len(d['rows'])==p['exposure']['rows'],'all positions')
    d['readback']=t.transfer.receipt(trace)

def capture(p,inputs,images,pilot,key,out):
    import observer,device
    mode=p['prior']['family']
    app,_=screen.fixed(mode)
    need(t.plan(t.nomination(mode,pilot,key))==p,'nomination changed')
    need(not out.exists(),'new output required')
    need(len(inputs)==(8 if mode=='six' else 28),'reference frames')
    t.transfer.inspect(inputs)
    active={k:images[k]for k in p['arms']}
    need(all(sha(v)==p['arms'][k]['image']for k,v in active.items()),'image identity')
    q,eng=observer.dependencies()
    precheck.wait_idle(q,0)
    contact=bp.Link(key,mode)
    out.mkdir()
    d=dict(**t.identity(p,False),rows=[],complete=False)
    try:
        with ExitStack() as session:
            watch=pdh_spacing.monitor(observer,session,d,q,contact.attach(eng))
            contact.mark('locked',d)
            watch.ready()
            contact.mark('idle',d)
            try:
                with ExitStack() as resources:
                    task=device.Work(resources,watch,d,d['arms'],active,inputs)
                    try:
                        contact.mark('active',d)
                        drive(app,device,p,d,watch,task)
                    finally:
                        watch.guard(True)
                        d['final_check']=True
                        if len(contact.records)==3:contact.mark('before_release',d)
            finally:
                watch.guard(True)
                d['after_release']=True
                if len(contact.records)==4:contact.mark('released',d)
                d['end_ns']=perf_counter_ns()-watch.t0
        d['complete']=True
        checked=t.check(d,p['prior'])
        need(t.nomination(mode,pilot,key)==p['prior'],'pilot changed during comparison')
        path=out/'observed.json.gz'
        save(path,d)
        raw=path.read_bytes()
        scope=contact.proof(d,raw)
        result=t.review(raw,scope,p['prior'])
        need(all(encode(result[k])==encode(v) for k,v in checked.items()),'saved result changed')
        save(out/'scope.json.gz',scope)
        save(out/'summary.json',result,False)
        with (out/'scope.local').open('xb')as f:f.write(bp.cs.seal(key,encode(scope),bp.STAGE))
        need(replay(mode,pilot,key,out)==result,'local replay')
        return result
    except BaseException as err:
        d.update(complete=False,exception_type=type(err).__name__)
        save(out/'partial.json.gz',d)
        raise

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=order.MODE)
    g=cli.add_mutually_exclusive_group()
    names=('RELEASE','NVRTC','REFERENCE')
    g.add_argument('--host',nargs=3,type=Path,metavar=names)
    g.add_argument('--audit',nargs=3,type=Path,metavar=('PILOT','LOCAL','HOLDOUT'))
    g.add_argument('--device',nargs=6,type=Path,metavar=names+('PILOT','LOCAL','NEW_OUTPUT'))
    a=cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolated process required')
    if not a.device:sys.addaudithook(fp_route.stop_external)
    q=t.locked()
    if a.audit:
        r=replay(a.mode,*a.audit)
    elif a.host or a.device:
        paths=a.host or a.device
        if a.device:
            pilot,key=(v.resolve(strict=True)for v in paths[3:5])
            out=paths[-1].resolve()
            need(not out.exists() and out.parent.is_dir(),'unused destination')
            p=t.plan(t.nomination(a.mode,pilot,key))
        root,tool,ref=(x.resolve(strict=True)for x in paths[:3])
        frames,images,arms=deck.host(a.mode,root,tool,ref)
        if not a.device:t.transfer.inspect(frames)
        need(t.locked()==q,'source changed')
        print('Host only preparation',a.mode,len(frames),len(arms),flush=True)
        if not a.device:return
        need(all(arms[k]==v for k,v in p['arms'].items()),'same programs')
        r=capture(p,frames,images,pilot,key,out)
    else:
        print('No device requested',a.mode,len(q['plans'][a.mode]['candidates']),sha(encode(q)))
        return
    print('Holdout only',r['mode'],r['pick'],r['known']['words'],r['score']['relative_counts'])
if __name__=='__main__':main()
