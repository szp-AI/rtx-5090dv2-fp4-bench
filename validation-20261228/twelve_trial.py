"""Separate twelve-fragment screen and time-matched FP4 comparisons.
CPU-only by default. The device path needs an idle card and original FP4 trials.
"""
from pathlib import Path
from contextlib import ExitStack
import argparse,sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import OPS,NS,WORDS,sha,number,need,read,encode,save,least_ps
import precheck,client_watch,pdh_spacing,section_limits as limits
import fp4_trial as primary,fp4_registry as reg,stream_device as sd,stream_meter as meter
import matched,mirror,twelve_build as build,twelve_inputs
SOURCE='twelve_trial.py section_limits.py pdh_pair.py pdh_spacing.py precheck.py client_watch.py balanced_history.py twelve_build.py twelve_inputs.py mirror.py matched.py stream_device.py stream_meter.py stream_protocol.py fp4_choices.py fp4_registry.py fp4_trial.py'.split()
FILES='twelve_build.json twelve_route.json twelve_inputs.json stream_plan.json fp4_inputs.json fp4_compile.json'.split()
BASE=mirror.BASE
AUX=mirror.AUX
PHASE=('screen','placebo','twelve','original')
SALT='fp4-twelve-27/1'
SCREEN=[2,3]
MARKER='12-mirrored-v2'
SPEC=read(root/'twelve_build.json')
ARMS={**primary.RULES['arms'],**{k:{attr:SPEC['cases'][k][attr] for attr in ('grid','nt','reg','source','image','ptx')}
                                for k in SPEC['selected']}}
TAGS=sorted([BASE,*SPEC['selected']])
def records(pick=None):
    if pick is None:
        for tag in TAGS:yield ('layout',0,-1,tag,1)
        for tag in reversed(TAGS):yield ('warmup',1,-1,tag,1)
        for x in matched.screen(TAGS,BASE,SCREEN,SALT):yield ('screen',x['index'],x['side'],x['arm'],4)
    else:
        need(pick==AUX or pick!=BASE and pick in ARMS,'probe')
        for tag in (BASE,pick):yield ('layout',0,-1,tag,1)
        for tag in (pick,BASE):yield ('warmup',1,-1,tag,1)
        for x in mirror.plan(pick):yield ('paired',x['index'],x['side'],x['arm'],4)

def plan():
    route=read(root/'twelve_route.json')
    need(build.report(SPEC['cases'])==SPEC and route['negative']==18,'build')
    need(sorted(route['images'])==SPEC['selected'] and all(route['images'][k]['source']==ARMS[k]['source'] for k in SPEC['selected']),'routes')
    need(len(ARMS)==79 and len({v['image'] for v in ARMS.values()})==len(ARMS),'binaries')
    need(len(mirror.cells(mirror.plan(AUX)))==512,'placebo')
    return dict(format=MARKER,dependencies={k:sha((root/k).read_bytes()) for k in SOURCE+FILES},
                tags=TAGS,screen=sha(encode(list(records()))),
                mirrored=sha(encode(mirror.plan(AUX))),phases=list(PHASE),salt=SALT,screen_inputs=SCREEN,
                scored_per_arm=4096,joint_history=5,marginal_lags=20,initial_repeats=4,device_run=False)
def pin():
    current=plan()
    need(encode(current)==encode(read(root/'twelve_plan.json')),'registered schedule')
    return sha(encode(current))

def select_original(scores):
    selected=scores['duration_choice']
    if selected!=BASE:return selected
    # When nothing was promoted, repeat the least negative worst-case margin
    # across both directions and both clocks. Never overwrite the original pick.
    pairs=[scores[k]['paired'] for k in primary.STAGES[1:]]
    return min((-min(z['percent'] for t in matched.CLOCKS for z in x['clocks'][t]['sides']),x['challenger'])
               for x in pairs)[1]
def actual(s):return BASE if s==AUX else s
def identity(phase,pick,parent):
    need(phase in PHASE,'phase')
    if phase=='screen':need(pick is None,'screen first')
    if phase=='placebo':need(pick==AUX,'paired alias')
    if phase=='twelve':need(pick in SPEC['selected'],'twelve')
    if phase=='original':need(pick in primary.RULES['arms'] and pick!=BASE,'previous candidate')
    names={actual(x[3]) for x in records(pick)}
    return dict(format=MARKER,plan=pin(),phase=phase,pick=pick,arms={k:ARMS[k] for k in sorted(names)},parent=parent,
                inputs=sha(encode(read(root/'twelve_inputs.json')['screen' if phase=='screen' else 'test'])))

def validate(d,phase,pick,parent):
    meta=identity(phase,pick,parent)
    need(d['complete'] is True and 'exception_type' not in d,'incomplete')
    need(encode(meta)==encode({k:d[k] for k in meta}),'trial identity')
    caps=d['device_capacity'];need(sorted(caps)==sorted(meta['arms']),'function set')
    for tag,n in caps.items():
        primary.require_capacity(n,ARMS[tag]['nt'],ARMS[tag]['reg'])
    seq=list(records(pick));r=d['rows'];n=len(r)
    need(n==len(seq) and len(d['checkpoints'])==2*n+15 and 0<d['end_ns']<(120 if not pick else 900)*NS,'size')
    cp=meter.replay(d,set(range(13))|{2*n+13,2*n+14})
    last=cp[12][1];timed=[]
    keys=set('phase index side tag count words errors boundaries include_start begin_ns end_ns checked_ns event_ns wall_ns'.split())
    for j,(x,target) in enumerate(zip(r,seq)):
        need(set(x)==keys and x['boundaries'] is True and all(type(x[k]) is int for k in keys-{'phase','tag','boundaries'}),'data type')
        need((x['phase'],x['index'],x['side'],x['tag'],x['count'])==target,'assignment')
        need(x['words']==x['count']*WORDS and x['errors']==0,'output errors')
        a,b,c,e=(x[t] for t in ('include_start','begin_ns','end_ns','checked_ns'))
        need(last<=a<(100 if not pick else 870)*NS and a<=cp[13+2*j][0]<=cp[13+2*j][1]<=b<c<=
             cp[14+2*j][0]<=cp[14+2*j][1]<=e<=cp[15+2*j][0],'time bounds')
        start=r[j-j%limits.FP_BLOCK]['include_start']
        limits.check_time(start,e,limits.FP_LIMIT)
        need(0<x['wall_ns']==c-b<1_400_000_000 and 0<x['event_ns']<1_200_000_000 and
             least_ps(x['event_ns'])<=(c-b+1_000_000)*1000,'CUDA event duration')
        if x['phase'] in ('screen','paired'):timed.append(x)
        last=e
    samples=d['samples']
    lo=max(i for i,x in enumerate(samples) if x['sample_ns']<=timed[0]['include_start'])
    hi=min(i for i,x in enumerate(samples) if x['start_ns']>=timed[-1]['checked_ns'])
    envelope=meter.region(d,lo,hi)
    res=dict(phase=phase,artifact=sha(encode(d)),telemetry=envelope,observed_without_gap=envelope['max_gap_ns']<=NS,
             capacity=caps,words=sum(t['words'] for t in r),launches=sum(t['count'] for t in r),device_pass=None)
    if phase=='screen':
        args=(TAGS,BASE,SCREEN,SALT)
        rank,details=matched.rank(primary.attach(timed,matched.screen(*args)),*args,OPS)
        res.update(rank=rank,details=details,pick=rank[0])
    else:
        v=primary.attach(timed,mirror.plan(pick))
        for z,x in zip(v,timed):z['checked_span_ns']=x['checked_ns']-x['include_start']
        res.update(pair=mirror.verify(pick,v))
    return res

def finish(scores,primary_result):
    out=dict(phases=scores,source_selection=primary_result['duration_choice'],evidence=sha(encode(primary_result)),
             status='short, diagnostic only',qualified=None)
    ok=all(x['observed_without_gap'] for x in scores.values())
    out['coverage']=ok;out['signals']={}
    for key in ('twelve','original'):
        out['signals'][key]=mirror.screen_signal(scores[key]['pair'],scores['placebo']['pair']) if ok else None
    return out
def run_all(original,fn):
    prev=sha(encode(original));out={}
    for phase in PHASE:
        pick=None if phase=='screen' else AUX if phase=='placebo' else out['screen']['pick'] if phase=='twelve' else select_original(original)
        out[phase]=score=fn(phase,pick,prev)
        prev=score['artifact']
    return finish(out,original)
def review(folder,original):
    prior=primary.audit(original)
    def check(phase,pick,parent):
        record=read(folder/(phase+'.json.gz'))
        client_watch.audit(record)
        pdh_spacing.audit(record)
        return validate(record,phase,pick,parent)
    out=run_all(prior,check)
    need(encode(out)==encode(read(folder/'result.json')),'changed results')
    return out

def hardware(release,nv,ref,target,orig,wait):
    data=twelve_inputs.build(release,ref,True)
    import observer,preflight,device
    q,eng=observer.dependencies()
    previous=primary.audit(orig) if orig is not None else None
    chosen=select_original(previous) if previous is not None else 'p2x4w8u32r'
    arms,*_=build.tools.setup(release)
    bins=preflight.compile_set(nv,arms)
    if chosen not in bins:bins.update(reg.load_bins(release,nv,[chosen]))
    more,meta=build.compile_cases(release,nv,SPEC['selected'])
    need(all(meta[k]==SPEC['cases'][k] for k in more) and sorted(more)==SPEC['selected'],'fresh binary check')
    bins.update(more)
    need(all(sha(v)==ARMS[k]['image'] for k,v in bins.items()),'binary revision')
    print('Host checks complete',pin(),len(more),'twelve images and',chosen,flush=True)
    if target is None:return
    need(previous is not None,'original screen required')
    target.mkdir()
    precheck.wait_idle(q,wait)
    def record(phase,pick,parent):
        d=dict(**identity(phase,pick,parent),complete=False,rows=[])
        if phase!='screen':primary.sleep(4)
        print('BEGIN',phase,pick,flush=True)
        try:
            with ExitStack() as level:
                obs=pdh_spacing.monitor(observer,level,d,q,eng)
                obs.ready()
                try:
                    with ExitStack() as es:
                        task=device.Work(es,obs,d,d['arms'],bins,data['screen' if not pick else 'test'])
                        try:
                            for j,x in enumerate(records(pick)):
                                d['rows'].append(limits.fp_batch(device,task,j,*x))
                                if (j+1)%limits.FP_BLOCK==0:print(phase,j+1,'batches',flush=True)
                        finally:
                            obs.guard(True);d['final_check']=True
                finally:
                    obs.guard(True);d['after_release']=True;d['end_ns']=primary.clock()-obs.t0
            client_watch.audit(d);pdh_spacing.audit(d)
            d['complete']=True
            score=validate(d,phase,pick,parent)
        except BaseException as exc:
            d['exception_type']=type(exc).__name__;d['complete']=False
            raise
        finally:save(target/(phase+'.json.gz'),d)
        print('VERIFIED',phase,score['launches'],'shots',score['words'],'words',flush=True)
        return score
    out=run_all(previous,record)
    save(target/'result.json',out,False)
    print('Independent review',review(target,orig)['signals'],flush=True)

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--original',type=Path)
    a.add_argument('--device',type=Path)
    a.add_argument('--build',nargs=3,type=Path,metavar=('RELEASE','NVRTC','REF'))
    a.add_argument('--review',type=Path);a.add_argument('--wait',type=int,default=35)
    args=a.parse_args()
    if args.review:
        need(args.original and not args.device and not args.build,'review')
        print(review(args.review,args.original)['signals'])
    elif args.build:
        need(not args.device or args.original,'paired source directory')
        hardware(*[p.resolve() for p in args.build],args.device,args.original,args.wait)
    else:
        need(args.device is None,'build required')
        print('offline plan',pin(),len(TAGS),[(p,sum(x[-1] for x in records(v))) for p,v in
                                 [('screen',None),('per pair',AUX)]])
if __name__=='__main__':main()
