"""Bounded paired trials for the 44-code screen, scale formats and 8-fragment layouts.
--fixtures and --host use no GPU. --device only operates on an already idle device.
"""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as clock
import sys,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import *
from stream_device import wait_idle
import fp4_registry as reg,fp4_choices as builder,matched,stream_meter
RULES=read(root/'stream_plan.json')
STAGES=('screen','r61','eight','scale')
def fixtures(release,reference,path):
    builder.setup(release)
    import preflight
    old=read(path) if path.is_file() else None
    out={};seen=set()
    for phase in STAGES:
        p,mat=preflight.offline(reference,old[phase]['seeds'] if old else None)
        q=p['inputs'];out[phase]=q
        for ((panels,desc),ans,n),d in zip(mat,q['samples']):
            need(((desc[:,8]==0x7f7f7f7f)|(desc[:,8]==0x7e7e7e7e)).all(),'exact scale family')
            need([sha(panels),sha(desc)]==d['input_sha256'] and sha(ans)==d['output_sha256'],'input binding')
            need(d['output_sha256'] not in seen,'overlap');seen.add(d['output_sha256'])
        del mat
    if old:need(old==out,'fixture identity')
    else:save(path,out,False)
    print('Independent fixture words',len(seen)*WORDS,flush=True)
from crossed import inputs as crossover_inputs
def checks(phase,pick=None,shift=0):
    ids=crossover_inputs('fp4',shift)
    need(phase!='screen' or shift==0,'fixed screen')
    if phase=='screen':
        tags=reg.pool()
        for k in tags:yield ('layout',0,-1,k,1)
        for k in reversed(tags):yield ('warmup',1,-1,k,1)
        x=RULES['screen']
        need(tags==x['tags'],'screen records')
        s=list(matched.screen(tags,'q0',x['inputs'],x['salt']))
        need(sha(encode(s))==x['digest'] and len(s)==x['batches'],'frozen schedule')
        for v in s:yield ('screen',v['index'],v['side'],v['arm'],4)
    else:
        need(phase in STAGES[1:] and pick in RULES['arms'] and pick!='q0','stage')
        for k in ('q0',pick):yield ('layout',0,-1,k,1)
        for k in (pick,'q0'):yield ('warmup',1,-1,k,1)
        for v in matched.schedule('q0',pick,ids):
            yield ('paired',v['index'],v['side'],v['arm'],4)
def attach(records,schedule):
    rows=[]
    for r,s in zip(records,schedule,strict=True):
        need((r['tag'],r['side'],r['index'])==(s['arm'],s['side'],s['index']),'assignment')
        rows.append(dict(**s,count=r['count'],wall_ns=r['wall_ns'],event_ns=r['event_ns']))
    return rows
def result(d,phase,pick=None,shift=0):
    ids=crossover_inputs('fp4',shift)
    need(type(d.get('shift',0)) is int and d.get('shift',0)==shift,'rotation')
    need(d['phase']==phase and d['complete'] is True and d['pick']==pick and d['input_sha256']==sha(encode(read(root/'fp4_inputs.json')[phase])),'scope')
    plan=list(checks(phase,pick,shift));rows=d['rows']
    keys=sorted({v[3] for v in plan})
    need(d['arms']=={k:RULES['arms'][k] for k in keys} and sorted(d['device_capacity'])==keys,'arms')
    for k in keys:
        n=d['device_capacity'][k];nt=d['arms'][k]['nt']
        need(number(n) and 0<n*nt<=1536,'occupancy')
    need(len(plan)==len(rows) and 0<d['end_ns']<120*NS,'trial volume')
    forced=set(range(13))|{13+2*len(rows),14+2*len(rows)}
    cp=stream_meter.replay(d,forced)
    need(len(cp)==15+len(rows)*2,'checkpoint count')
    last=cp[12][1];launches=0;words=0;groups=[]
    for j,(row,s) in enumerate(zip(rows,plan)):
        need(set(row)==set('phase index side tag count words errors boundaries include_start begin_ns end_ns checked_ns event_ns wall_ns'.split()),'row data')
        need(all(type(val) is int for k,val in row.items() if k not in ['phase','tag','boundaries']),'types')
        need((row['phase'],row['index'],row['side'],row['tag'],row['count'])==s,'ordered assignments')
        n=s[-1];launches+=n;words+=row['words']
        need(row['words']==WORDS*n and row['errors']==0 and row['boundaries'] is True,'comparison checks')
        a,b,c,e=(row[t] for t in ('include_start','begin_ns','end_ns','checked_ns'))
        need(last<=a<=cp[13+2*j][0]<=cp[13+2*j][1]<=b<c<=cp[14+2*j][0]<=cp[14+2*j][1]<=e,'brackets')
        need(0<row['wall_ns']==c-b<1_400_000_000 and 0<row['event_ns']<1_200_000_000,'times')
        last=e
        if s[0] in ('screen','paired'):groups.append(row)
    need(last<cp[-2][0],'end checks')
    samples=d['samples']
    i=max(i for i,x in enumerate(samples) if x['sample_ns']<=groups[0]['include_start'])
    j=min(j for j,x in enumerate(samples) if x['start_ns']>=groups[-1]['checked_ns'])
    envelope=stream_meter.region(d,i,j)
    out=dict(phase=phase,launches=launches,words=words,telemetry=envelope,qualification=False,capacity=d['device_capacity'])
    if phase=='screen':
        x=RULES['screen']
        args=(reg.pool(),'q0',x['inputs'],x['salt'])
        score=attach(groups,matched.screen(*args))
        rank,values=matched.rank(score,*args,OPS)
        cases=reg.cases()
        picks=dict(eight=next(k for k in rank if cases[k]['plan']['base']=='eight'),
                  scale=next(k for k in rank if cases[k]['plan']['scale']!='e8x4'))
        out.update(rank=rank,screen=values,picks=picks)
    else:
        args=('q0',pick,ids)
        out.update(paired=matched.contrast(attach(groups,matched.schedule(*args)),*args))
    return out
def nominate(scores):
    candidates=[]
    for s in STAGES[1:]:
        pair=scores[s]['paired']
        if pair['eligible_for_duration']:
            worst=min(v['percent'] for c in matched.CLOCKS for v in pair['clocks'][c]['sides'])
            candidates.append((-worst,pair['challenger']))
    return min(candidates)[1] if candidates else 'q0'
def legacy(folder):
    import review,balance
    a=folder/'measured.json.gz';b=folder/'paired.json.gz'
    first=read(a);second=read(b);primary=review.frozen()
    balance.validate(primary,first,sha(a.read_bytes()),balance.frozen(primary),second)
    return dict(pick=first['winner'],measured=sha(a.read_bytes()),paired=sha(b.read_bytes()))
def stage(plan,bins,data,quiet,eng,phase,pick,where,shift=0):
    import device,observer
    keys=sorted({z[3] for z in checks(phase,pick,shift)})
    d=dict(rows=[],arms={k:RULES['arms'][k] for k in keys},phase=phase,pick=pick,complete=False,
           input_sha256=sha(encode(plan['inputs'])))
    if shift:d['shift']=shift
    try:
        with ExitStack() as stacks:
            watch=observer.Monitor(stacks,d,quiet,eng);watch.ready()
            try:
                with ExitStack() as es:
                    job=device.Work(es,watch,d,d['arms'],bins,data)
                    try:
                        for row in checks(phase,pick,shift):d['rows'].append(job.run(*row))
                    finally:
                        watch.guard(True);d['final_check']=True
            finally:
                watch.guard(True);d['after_release']=True;d['end_ns']=clock()-watch.t0
            d['complete']=True
            score=result(d,phase,pick,shift)
    except BaseException as err:
        d['complete']=False;d['exception_type']=type(err).__name__
        raise
    finally:save(where/(phase+'.json.gz'),d)
    print('VERIFIED',phase,'inputs',len(data),'launches',score['launches'],flush=True)
    return score
def hardware(args,release,nv,ref):
    arms,*_=builder.setup(release)
    import observer,preflight
    need(reg.all_arms(arms)==RULES['arms'],'registry')
    docs=read(root/'fp4_inputs.json')
    batches={}
    for s in STAGES:
        p,v=preflight.offline(ref,docs[s]['seeds'])
        need(p['inputs']==docs[s],'reference replay')
        batches[s]=(p,v)
    bins=reg.load_bins(release,nv,reg.pool())
    extra=preflight.compile_set(nv,arms)
    for k in set(extra)&set(bins):need(extra[k]==bins[k],'compilation agreement')
    bins.update(extra)
    need(len(bins)==len(RULES['arms']),'eligible binaries')
    quiet,eng=observer.dependencies()
    print('CPU controls and',len(bins),'binaries verified',flush=True)
    if args.host:return
    where=args.device.resolve()
    previous=legacy(args.r61.resolve())
    where.mkdir();save(where/'legacy.json',previous,False)
    wait_idle(quiet,args.wait)
    scores={}
    for phase in STAGES:
        pick=None if phase=='screen' else previous['pick'] if phase=='r61' else scores['screen']['picks'][phase]
        print('STAGE',phase,pick,flush=True)
        q=stage(batches[phase][0],bins,batches[phase][1],quiet,eng,phase,pick,where)
        scores[phase]=q
        del batches[phase]
    scores['duration_choice']=nominate(scores)
    save(where/'result.json',scores,False)
    print('DURATION CHOICE',scores['duration_choice'],flush=True)
def bounded_telemetry(d,summary):
    """Rebuild the alternate validation branch's four gap bounds from the original.
    Only called after result() has checked the full schedule, outputs and guards.
    """
    for arm,blocks in d['device_capacity'].items():
        nt,reg=(d['arms'][arm][x] for x in ('nt','reg'))
        need(0<nt<=1024 and 0<reg<=255 and 0<blocks<=32 and
             blocks*nt<=1536 and blocks*nt*reg<=65536,'capacity bound')
    for r in d['rows']:
        need(999*r['event_ns']-2_000_000<=1000*(r['wall_ns']+1_000_000),'event span')
    scored=[r for r in d['rows'] if r['phase'] in ('screen','paired')]
    left=scored[0]['include_start']
    right=scored[-1]['checked_ns']
    # Keep exactly the adjacent sample pairs intersecting this bracket.
    gaps=dict(entry_gap_ns=0,energy_gap_bound_ns=0,power_gap_bound_ns=0,sample_gap_bound_ns=0)
    count=1
    for a,b in zip(d['samples'],d['samples'][1:]):
        if b['sample_ns']<=left or a['start_ns']>=right:
            continue
        count+=1
        for key,lo,hi in (('entry_gap_ns','start_ns','start_ns'),
                          ('energy_gap_bound_ns','e0_ns','e1_ns'),
                          ('power_gap_bound_ns','e1_ns','sample_ns'),
                          ('sample_gap_bound_ns','start_ns','sample_ns')):
            gaps[key]=max(gaps[key],b[hi]-a[lo])
    need(count==summary['n'] and gaps['entry_gap_ns']==summary['max_gap_ns'],'sample bracket')
    return dict(summary,**gaps,max_gap_ns=max(gaps.values()))

def audit(where):
    d=read(where/'legacy.json');z={}
    saved=read(where/'result.json')
    bounded='entry_gap_ns' in saved['screen']['telemetry']
    for stage in STAGES:
        pick=None if stage=='screen' else d['pick'] if stage=='r61' else z['screen']['picks'][stage]
        doc=read(where/(stage+'.json.gz'))
        z[stage]=result(doc,stage,pick)
        if bounded:
            z[stage]['telemetry']=bounded_telemetry(doc,z[stage]['telemetry'])
    z['duration_choice']=nominate(z)
    need(encode(z)==encode(saved),'results')
    return z
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('release',type=Path);a.add_argument('compiler',type=Path);a.add_argument('reference',type=Path)
    m=a.add_mutually_exclusive_group(required=True)
    m.add_argument('--fixtures',action='store_true');m.add_argument('--host',action='store_true');m.add_argument('--device',type=Path)
    a.add_argument('--r61',type=Path);a.add_argument('--wait',type=int,default=120)
    args=a.parse_args()
    rel=args.release.resolve();ref=args.reference.resolve()
    if args.fixtures:fixtures(rel,ref,root/'fp4_inputs.json')
    else:
        need(args.host or args.r61,'paired R61 evidence required')
        hardware(args,rel,args.compiler.resolve(),ref)
if __name__=='__main__':main()
