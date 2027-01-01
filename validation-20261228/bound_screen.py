"""Optional stronger identity evidence for two unchanged finite plans.

Default and --audit modes run on CPU only. --device requires an already
exclusive and idle card, existing study anchor and new output directory.
No settings, processes or sensors are modified.
"""
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns
import sys,argparse
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import bound_pair as bp
from stream_protocol import read,save,sha,encode,need,NS
import precheck,pdh_spacing,section_limits

def module(mode):
    if mode=='six':import six_pilot as app
    else:
        need(mode=='mosaic','pilot')
        import mosaic_pilot as app
    return app
def fixed(mode):
    app=module(mode)
    plan=app.design.locked()
    f=HERE/'bound_plan.json'
    contract=read(f)
    need(contract['plans'][mode]==sha(encode(plan)) and
         contract['runner']==bp.files() and contract['schema']==bp.VERSION,'runner or pilot changed')
    return app,plan
def replay(mode,folder,local):
    app,_=fixed(mode)
    source=(folder/'observed.json.gz').read_bytes()
    info=app.loads(source)
    need(encode(info)==(folder/'summary.json').read_bytes() and info['gap_ok'],'observation')
    d=read(folder/'observed.json.gz')
    r=read(folder/'scope.json.gz')
    bp.cs.confirm(local,encode(r),bp.STAGE,(folder/'scope.local').read_bytes())
    result=bp.audit(mode,d,source,r)
    print('Local binding, verified aggregate',result)
    return result

def capture(app,out,plan,inputs,images,local,mode):
    import observer,device
    q,eng=observer.dependencies()
    need(not out.exists(),'new observation directory')
    precheck.wait_idle(q,0)
    link=bp.Link(local,mode)
    out.mkdir()
    d=dict(**app.identity(plan,False),rows=[],complete=False)
    path=out/'observed.json.gz'
    try:
        with ExitStack() as session:
            monitor=pdh_spacing.monitor(observer,session,d,q,link.attach(eng))
            link.mark("locked",d)
            monitor.ready()
            link.mark("idle",d)
            try:
                with ExitStack() as resources:
                    task=device.Work(resources,monitor,d,d['arms'],images,inputs)
                    try:
                        link.mark('active',d)
                        app.capacity(d['arms'],d['device_capacity'])
                        last=app.validate_new(d,0)
                        for i,row in enumerate(app.design.records(plan['deck'])):
                            need(perf_counter_ns()-monitor.t0<(plan['max_seconds']-2)*NS,'launch ceiling')
                            need(perf_counter_ns()-monitor.t0-d['samples'][-1]['start_ns']<=NS,'lost meter')
                            result=section_limits.fp_batch(device,task,i,*row)
                            d['rows'].append(result)
                            last=app.validate_new(d,last)

                    finally:
                        monitor.guard(True)
                        d['final_check']=True
                        link.mark('before_release',d)
            finally:
                monitor.guard(True)
                d['after_release']=True
                link.mark('released',d)
                d['end_ns']=perf_counter_ns()-monitor.t0
        d['complete']=True
        observed=app.audit(d)
        need(observed['gap_ok'],'meter completeness')
    except BaseException as err:
        d.update(complete=False,exception_type=type(err).__name__)
        save(out/'partial.json.gz',d)
        raise
    save(path,d)
    report=app.loads(path.read_bytes())
    need(report==dict(observed,capture=sha(path.read_bytes())),'replayed clock values')
    save(out/'summary.json',report,False)
    proof=link.proof(d,path.read_bytes())
    save(out/'scope.json.gz',proof)
    with (out/'scope.local').open('xb') as f:f.write(bp.cs.seal(local,encode(proof),bp.STAGE))
    replay(mode,out,local)
    print('Bound screen only',report['observed_words'],flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('six','mosaic'))
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--audit',type=Path,nargs=2,metavar=('OUTPUT','LOCAL'))
    group.add_argument('--host',type=Path,nargs=3,metavar=('RELEASE','NVRTC','REFERENCE'))
    group.add_argument('--device',type=Path,nargs=5,metavar=('RELEASE','NVRTC','REFERENCE','LOCAL','NEW_OUTPUT'))
    args=parser.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolated process required')
    app,plan=fixed(args.mode)
    if args.audit:return replay(args.mode,*args.audit)
    paths=args.host or args.device
    if not paths:
        print('No device requested',sha(encode(plan)),plan['exposure']['verified_words'])
        return
    root,tool,ref=[p.resolve(strict=True) for p in paths[:3]]
    frames=app.deck.prepare(root,ref)
    images=app.deck.compile_all(root,tool)
    need(fixed(args.mode)==(app,plan),'locked files')
    print('CPU references and offline compilation passed',len(frames),len(images),flush=True)
    if args.device:
        local=paths[3].resolve(strict=True)
        capture(app,paths[4].resolve(),plan,frames,images,local,args.mode)
if __name__=='__main__':main()
