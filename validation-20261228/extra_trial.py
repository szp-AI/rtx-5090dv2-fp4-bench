"""Bounded hardware test of row producers. A local deterministic calculation only.
No pool, worker, wallet, account or device policy interfaces. A synthetic rate
measures matrix multiply-accumulates only, including the original result checks.
"""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as clock
import argparse,sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import need,save,read,encode,sha,NS,number,least_ps
import extra_plan as plan,extra_layout as build,section_limits as limits
import k780_trial as k,stream_meter as meter,client_watch,pdh_spacing,precheck
def validate(d):
    need(d['complete'] is True and 'exception_type' not in d and d['binding']==plan.sealed(),'trial binding')
    rule=plan.contract();tags=rule['eligible']
    need(plan.MAC==k.MAC and d['capacity']=={s+t:1 for s in tags for t in ('','_check')},'configuration')
    groups=plan.sections(tags)
    n=15+sum(1+3*len(tags)+len(q) for q in groups)
    need(len(d['checkpoints'])==n and 0<d['end_ns']<900*NS,'checkpoint count')
    cps=meter.replay(d,set(range(13))|{n-2,n-1})
    mark=d['bench_start_ns']
    need(number(mark) and cps[11][1]<=mark<=cps[12][0],'time origin')
    meta=read(root/'k780_inputs.json')['records']
    pos=13;rx=0;validations=0;timeline=[]
    for group in groups:
        r=meta[group[0]['index']]
        section=cps[pos][0];pos+=1
        for tag in tags:
            v=dict(tag=tag,seed=r['seed'],digest=r['digests'],physical=r['digests'],lanes=k.COUNT,
                   guards=True,stopped=True,selected=r['selected'],count=r['selections'])
            need(validations<len(d['checks']) and encode(d['checks'][validations])==encode(v),'lane results')
            validations+=1;pos+=3
        for step in group:
            need(rx<len(d['rows']),'short run')
            x=d['rows'][rx];rx+=1
            need(set(x)==set(step)|set('count begin end wall_ns event_ns pre selected'.split()) and
                 encode({key:x[key] for key in step})==encode(step),'placement')
            need(all(number(x[key]) for key in ('count','begin','end','wall_ns','event_ns','selected'))
                 and x['count']==4 and x['selected']==4*r['selections'],'selected results')
            a,b=mark+x['begin'],mark+x['end']
            limits.check_time(section,b,limits.K_LIMIT)
            need(cps[pos][1]<=a<b<=cps[pos+1][0] and 0<x['event_ns']<800_000_000 and
                x['wall_ns']==b-a<NS and least_ps(x['event_ns'])<=1000*(b-a+1_000_000),'timed batch')
            power,temp,hz,u,flags,cap=x['pre']
            need(all(type(t) in (int,float) and 0<=t<1e15 for t in x['pre']) and power<2000 and temp<63 and
                 cap==400 and u<=100 and number(flags) and not flags&232,'device thresholds')
            pos+=1;timeline.append((a,b))
    need(pos+2==n and rx==len(d['rows']) and rx*4==rule['launches']
         and validations==len(d['checks'])==8*len(tags),'trial completion')
    samples=d['samples']
    i=max(t for t,q in enumerate(samples) if q['sample_ns']<=timeline[0][0])
    j=min(t for t,q in enumerate(samples) if q['start_ns']>=timeline[-1][1])
    stats=meter.region(d,i,j)
    compact=dict(plan=d['binding'],max_gap_ns=stats['max_gap_ns'],pool_th=None,series=plan.compress(d['rows'],tags))
    q=plan.verify(compact)
    return dict(checked_lanes=k.COUNT*validations,distinct_lanes=4*k.COUNT,artifact=sha(encode(d)),
                measurements=q,telemetry=stats),compact
def review(folder):
    d=read(folder/'samples.json.gz')
    client_watch.audit(d);pdh_spacing.audit(d)
    out,aggregate=validate(d)
    need(encode(read(folder/'result.json'))==encode(out),'replayed result')
    return out,aggregate
def collect(mods,values,bins,folder,wait):
    full,trial,observer,quiet,eng=mods
    rule=plan.contract();tags=rule['eligible']
    for name in tags:full.SPECS[name]=(0,0,0,0)
    trial.TAGS[:]=tags
    d=dict(binding=plan.sealed(),complete=False,checks=[],rows=[])
    folder.mkdir()
    try:
        precheck.wait_idle(quiet,wait)
        with ExitStack() as stack:
            watch=pdh_spacing.monitor(observer,stack,d,quiet,eng)
            watch.ready()
            try:
                with ExitStack() as es:
                    b=limits.matrix(trial)(es,watch,bins,d)
                    d['bench_start_ns']=b.t0-watch.t0
                    d['capacity']={key:q['resident_ctas'] for key,q in b.meta.items()}
                    watch.guard(True)
                    for group in plan.sections(tags):
                        b.begin_section()
                        with ExitStack() as stage:
                            b.bind(stage,values[group[0]['index']])
                            for tag in tags:b.verify(tag)
                            for step in group:
                                a,z,t,pre,count=b.batch(step['arm'],4)
                                d['rows'].append(dict(**step,count=4,begin=a,end=z,wall_ns=z-a,event_ns=t,
                                    pre=pre,selected=count))
                        b.check_section()
                        print('Checked batches',len(d['rows']),flush=True)
                    watch.guard(True);d['final_check']=True
            finally:
                watch.guard(True);d['after_release']=True;d['end_ns']=clock()-watch.t0
        client_watch.audit(d);pdh_spacing.audit(d)
        d['complete']=True
        out,aggregate=validate(d)
    except BaseException as exc:
        d['complete']=False;d['exception_type']=type(exc).__name__
        raise
    finally:save(folder/'samples.json.gz',d)
    save(folder/'result.json',out,False)
    evidence=review(folder)
    need(encode(evidence)==encode((out,aggregate)),'readback')
    return evidence
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--device',type=Path)
    p.add_argument('--build',nargs=4,type=Path,metavar=('LAB','RELEASE','SOURCE','NVRTC'))
    p.add_argument('--review',type=Path)
    p.add_argument('--wait',type=int,default=120)
    a=p.parse_args()
    print('Protocol',plan.sealed(),flush=True)
    if a.review:
        need(not a.device and not a.build,'replay')
        out,doc=review(a.review)
        path=root/'extra_summary.json'
        if not path.exists():save(path,doc,False)
        need(encode(read(path))==encode(doc),'summary')
    else:
        need(a.build,'compile before using GPU')
        lab,rel,old,nv=[x.resolve() for x in a.build]
        mods=k.load_lab(lab,rel)
        data,ref=k.fixture(mods[1])
        need(encode(read(root/'k780_inputs.json'))==encode(ref),'CPU inputs')
        bins,record=build.compile_set(lab,old,nv)
        need(encode(record)==encode(read(root/'extra_build.json')),'fresh image')
        if not a.device:
            print('Host preparation verified');sys.exit(0)
        out,doc=collect(mods,data,bins,a.device.resolve(),a.wait)
    print('Checked lanes',out['checked_lanes'],'follow-up',out['measurements']['retest'])

