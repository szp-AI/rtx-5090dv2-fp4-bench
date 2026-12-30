"""Finite, manually started mosaic screen. An already idle card is mandatory.
Offline verification is the default. Never stops a miner or alters GPU settings.
"""
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns
import argparse,sys,gzip,json
HERE=Path(__file__).resolve().parent
ROOT=HERE if (HERE/'six_pilot.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(ROOT)]
from stream_protocol import need,number,read,encode,sha,NS,WORDS,least_ps,save
import mosaic_setup as deck,mosaic_plan as design
import precheck,client_watch,pdh_spacing,stream_meter,section_limits

KEYS=set(('schema kind plan sources arms complete rows device_capacity end_ns samples checkpoints rechecks '
          'seen final_check after_release gpu_clients pdh_pair pdh_spacing').split())
ROW=set('phase index side tag count words errors boundaries include_start begin_ns end_ns checked_ns event_ns wall_ns'.split())

def identity(plan,fixture):
    extra={'fixture':True} if fixture else {}
    return dict(**extra,schema=design.VERSION,kind='simulation' if fixture else 'observation',
        plan=sha(encode(plan)),sources=plan['source'],arms=plan['arms'])

def capacity(arms,caps):
    need(set(caps)==set(arms),'all active block counts')
    bound={}
    for k,y in arms.items():
        n=caps[k]
        need(number(n) and 1<=n<=32 and n*y['nt']<=1536 and
            n*y['nt']*y['reg']<=65536,'resident block bounds')
        # Static launch geometry and the driver response are not an occupancy trace.
        bound[k]=dict(blocks_if_even=y['grid']//170,max_active_blocks_per_sm=n,
                      warps_per_block=y['nt']//32,measured_overlap=None)
    return bound

def audit(d,fixture=False):
    plan=design.locked()
    need(set(d)==(KEYS|{'fixture'} if fixture else KEYS) and d['complete'] is True,'complete observation')
    meta=identity(plan,fixture)
    need(encode(meta)==encode({k:d[k] for k in meta}),'identity or simulation flag')
    cap=capacity(plan['arms'],d['device_capacity'])
    seq=list(design.records(plan['deck']))
    need(design.geometry(seq)==plan['exposure'] and len(d['rows'])==len(seq),'schedule')
    n=len(seq);rows=d['rows']
    need(0<d['end_ns']<plan['max_seconds']*NS and len(d['checkpoints'])==2*n+15,'time ceiling')
    client_watch.audit(d);pdh_spacing.audit(d)
    cp=stream_meter.replay(d,set(range(13))|{2*n+13,2*n+14})
    prior=cp[12][1]
    for i,(r,want) in enumerate(zip(rows,seq,strict=True)):
        need(set(r)==ROW and r['boundaries'] is True and
            all(type(r[k]) is int for k in ROW-{'phase','tag','boundaries'}),'types')
        need(tuple(r[k] for k in ('phase','index','side','tag','count'))==want,'assigned row')
        need(r['errors']==0 and r['words']==want[4]*WORDS,'lane results')
        a,b,c,e=(r[k] for k in ('include_start','begin_ns','end_ns','checked_ns'))
        tick=13+2*i
        need(prior<=a<=cp[tick][0]<=cp[tick][1]<=b<c<=cp[tick+1][0]<=cp[tick+1][1]<=e<=
             cp[tick+2][0] and b>a and e>c,'guard placement')
        prior=e
        section_limits.check_time(rows[i-i%512]['include_start'],e,100*NS)
        need(0<r['wall_ns']==c-b<1400000000 and 0<r['event_ns']<1200000000 and
             least_ps(r['event_ns'])<=(c-b+1000000)*1000,'timing pairs')
    need(sum(r['words'] for r in rows)==plan['exposure']['verified_words'],'full check total')
    # Include the layout and scale tests too. Keep the surrounding samples.
    samples=d['samples']
    left=max(i for i,q in enumerate(samples) if q['sample_ns']<=rows[0]['include_start'])
    right=min(i for i,q in enumerate(samples) if q['start_ns']>=rows[-1]['checked_ns'])
    meter=stream_meter.region(d,left,right)
    need(all(0<q['W'] for q in samples) and all(0<x['W'] for _,_,_,a,b in d['rechecks'] for x in (a,b)),'power reads')
    need(meter["max_gap_ns"]<=NS,"missing load readings")
    report=design.summarize(rows,d['device_capacity'])
    report.update(kind=d['kind'],plan=d['plan'],capacity=cap,sample_bounds=[left,right],
        elapsed_energy_ns_x2=meter['elapsed_ns_x2'],energy_mJ=meter['energy_mJ'],
        max_gap_ns=meter['max_gap_ns'],peak_C=max(q['C'] for q in samples),
        gap_ok=meter['max_gap_ns']<=NS,observations=len(samples))
    return report

def loads(blob,fixture=False):
    raw=gzip.decompress(blob)
    d=json.loads(raw)
    need(encode(d)==raw,'canonical record')
    return dict(audit(d,fixture),capture=sha(blob))

def validate_new(d,at):
    s=d['samples']
    for v in s[at:]:
        need(v['W']>0 and v['C']<63 and v['limit']==v['enforced']==400 and
             not v['flags']&232 and v['compute']<.5 and v['external']<35,'state')
    for i in range(max(13,at),len(s)):
        lo=s[i-1];hi=s[i]
        need(hi['sample_ns']-lo['start_ns']<=NS,'measurement gap')
    return len(s)

def capture(out,plan,inputs,images):
    import observer,device
    q,eng=observer.dependencies()
    need(not out.exists(),'new observation directory')
    precheck.wait_idle(q,0)
    out.mkdir()
    d=dict(**identity(plan,False),rows=[],complete=False)
    path=out/'observed.json.gz'
    try:
        with ExitStack() as session:
            monitor=pdh_spacing.monitor(observer,session,d,q,eng)
            monitor.ready()
            try:
                with ExitStack() as resources:
                    task=device.Work(resources,monitor,d,d['arms'],images,inputs)
                    try:
                        capacity(d['arms'],d['device_capacity'])
                        last=validate_new(d,0)
                        for i,row in enumerate(design.records(plan['deck'])):
                            need(perf_counter_ns()-monitor.t0<(plan['max_seconds']-2)*NS,'launch ceiling')
                            need(perf_counter_ns()-monitor.t0-d['samples'][-1]['start_ns']<=NS,'lost meter')
                            result=section_limits.fp_batch(device,task,i,*row)
                            d['rows'].append(result)
                            last=validate_new(d,last)
                            if i>=374 and (i-373)%52==0:print('Checked',i+1,'batches',flush=True)
                    finally:
                        monitor.guard(True)
                        d['final_check']=True
            finally:
                monitor.guard(True)
                d['after_release']=True
                d['end_ns']=perf_counter_ns()-monitor.t0
        d['complete']=True
        observed=audit(d)
        need(observed['gap_ok'],'meter completeness')
    except BaseException as err:
        d.update(complete=False,exception_type=type(err).__name__)
        save(out/'partial.json.gz',d)
        raise
    save(path,d)
    report=loads(path.read_bytes())
    need(report==dict(observed,capture=sha(path.read_bytes())),'replayed clock values')
    save(out/'summary.json',report,False)
    print('Screen only',report['observed_words'],report['fastest_ns'],flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group()
    group.add_argument('--audit',type=Path)
    group.add_argument('--host',nargs=3,type=Path,metavar=('RELEASE','NVRTC','REFERENCE'))
    group.add_argument('--device',nargs=4,type=Path,metavar=('RELEASE','NVRTC','REFERENCE','NEW_OUTPUT'))
    args=p.parse_args()
    plan=design.locked()
    if args.audit:
        print(encode(loads(args.audit.read_bytes())).decode())
        return
    dirs=args.host or args.device
    if not dirs:
        print('No device requested',sha(encode(plan)),plan['exposure']);return
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolated process required')
    root,tool,ref=[v.resolve(strict=True) for v in dirs[:3]]
    frames=deck.prepare(root,ref)
    bins=deck.compile_all(root,tool)
    need(design.locked()==plan,'locked sources')
    print('Fresh references, offline compilation passed',len(frames),len(bins),flush=True)
    if args.device:capture(args.device[3].resolve(),plan,frames,bins)
if __name__=='__main__':main()
