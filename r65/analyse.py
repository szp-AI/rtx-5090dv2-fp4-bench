"""Replay counters by range name, keeping measurements of different launches separate."""
from pathlib import Path
from collections import Counter
from statistics import median
import sys,json,gzip,math
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import design as d
import clients
from design import TAGS,MODES,need,enc,digest
def sources():
    return {n:digest((here/n).read_bytes()) for n in ['design.py','device65.py','analyse.py','clients.py']}
def positive(x):return type(x) is int and 0<x<2**53
def counters(group,rec,rows):
    mode=group['mode']
    need(mode in MODES[1:] and len(rows)==16 and
         set(rec)==set('metrics raw dropped passes planned event_ns manual'.split()),'counter fields')
    names=['x%02d_%s_%d_%d'%(i,t,group['index'],i) for i,t in enumerate(group['tags'])]
    need(rec['manual'] is True and type(rec['dropped']) is type(rec['passes']) is int and
         rec['dropped']==0 and rec['passes']==1 and rec['metrics']==d.columns(mode),'one pass')
    need(rec['planned']==names and len(set(names))==len(rec['raw'])==16,'range count')
    need(rec['event_ns']==[v['event_ns'] for v in rows] and all(positive(x) for x in rec['event_ns']),'launch times')
    src={r['name']:r['counters'] for r in rec['raw'] if set(r)=={'name','counters'}}
    need(set(src)==set(names),'exact range names')
    observations=[]
    for i,label in enumerate(names):
        counts=src[label]
        need(len(counts)==5 and all(type(n) in (int,float) and math.isfinite(n) and 0<=n<2**53 for n in counts),'counts')
        e,a,t,r,x=counts
        need(e>=a>0 and t==d.INST,'elapsed, active or Tensor count')
        need(rows[i]['tag']==group['tags'][i] and rows[i]['index']==group['index'],'range association')
        observations.append(counts)
    return observations
def breakdown(data,mode):
    n=len(data)
    need(n==24,'replications')
    times=[z[0] for z in data]
    wall=sum(r['wall_ns'] for r in times)
    event=sum(r['event_ns'] for r in times)
    full=sum(r['checked_ns']-r['include_start'] for r in times)
    out=dict(n=n,wall_ns=wall,event_ns=event,checked_ns=full,
             wall_TOPS=n*d.OPS/(1000*wall),event_TOPS=n*d.OPS/(1000*event),
             with_checks_TOPS=n*d.OPS/(1000*full))
    if mode=='none':return out
    q=[z[1] for z in data]
    e,a,t,r,x=[math.fsum(c) for c in zip(*q)]
    tx=[v[2]/v[1] for v in q]
    out.update(elapsed=e,active=a,tensor=t,eligible=r,extra=x,active_fraction=a/e,
               T_A=t/a,R_A=r/a,X_A=x/a,T_E=t/e,R_T=r/t,X_T=x/t,
               T_A_median=median(tx),T_A_range=[min(tx),max(tx)])
    if mode=='W':out['R_W']=r/x if x else None
    return out
def review_run(doc):
    need(set(doc)==set('client_checks complete code plan host_sizes device_sizes availability_bytes rows groups samples checkpoints rechecks seen final_check after_release end_ns device_capacity'.split()),'device record')
    spec=d.schema()
    need(doc['complete'] is True and doc['code']==sources() and doc['plan']==digest(enc(spec)),'program')
    for key in ['host_sizes','device_sizes']:
        x=doc[key]
        need(set(x)==set(MODES[1:]) and all(positive(b) for b in x.values()),'counter configuration')
    need(positive(doc['availability_bytes']) and doc['availability_bytes']<2**24,'availability')
    limits=d.capacity(spec,doc['device_capacity'])
    rows=doc['rows']
    need(len(rows)==588 and len(doc['groups'])==36,'volume')
    order=[('warm' if i else 'layout',i,j,t) for i in range(3) for j,t in enumerate(TAGS)]
    for g in spec['order']:
        for i,t in enumerate(g['tags']):
            order.append(('plain' if g['mode']=='none' else 'profiled',g['index'],i,t))
    last=0;excess=[]
    for v,label in zip(rows,order,strict=True):
        need(set(v)==set('phase index slot tag words errors boundaries include_start begin_ns end_ns checked_ns wall_ns event_ns'.split()),'row')
        need(all(type(x) is int and 0<=x<2**53 for k,x in v.items() if k not in ('phase','tag','boundaries')),'row type')
        need(tuple(v[k] for k in ('phase','index','slot','tag'))==label,'planned order')
        need(v['words']==d.WORDS and v['boundaries'] is True and v['errors']==0,'output')
        a,b,c,e=[v[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need(last<a<b<c<e and a<100*10**9 and 0<c-b==v['wall_ns']<1400*10**6 and
             0<v['event_ns']<1200*10**6,'timing')
        if 999*v['event_ns']-2000000>1000*v['wall_ns']:excess.append(len(excess))
        last=e
    sys.path.insert(0,str(d.base/'r61'))
    import review
    observation=review.meter(doc,rows,first=12,required=('plain','profiled'))
    pairs=clients.sequence(doc)
    need(all(q['W']>0 for r in doc['rechecks'] for q in r[3:]),'recheck power')
    d.pin(d.base/'r64/power_interval.py','194d398170336292bae73f7e7b29e56d32fc6be0e77d3cc31d678f1f00f6c7e5')
    sys.path.insert(0,str(d.base/'r64'))
    import power_interval
    electrical=power_interval.compare(doc['samples'],rows[0]['include_start'],rows[-1]['checked_ns'])
    times=doc['samples'][12:-1]
    gap=max(b['e1_ns']-a['e0_ns'] for a,b in zip(times,times[1:]))
    # Eligibility for comparisons is separate from any performance decision.
    sound=not excess and gap<=10**9 and electrical['consistent'] is not False
    buckets={m:{t:[] for t in TAGS} for m in MODES}
    for j,(g,cap) in enumerate(zip(spec['order'],doc['groups'],strict=True)):
        block=rows[12+16*j:28+16*j]
        mode=g['mode']
        if mode=='none':
            need(cap is None,'unprofiled')
            counters_list=[None]*16
        else:counters_list=counters(g,cap,block)
        for row,z in zip(block,counters_list,strict=True):
            buckets[mode][row['tag']].append((row,z))
    scores={m:{t:breakdown(buckets[m][t],m) for t in TAGS} for m in MODES}
    for m in MODES:
        for k,v in scores[m].items():
            v['wall_ns_vs_plain']=v['wall_ns']/scores['none'][k]['wall_ns']
            v['event_ns_vs_plain']=v['event_ns']/scores['none'][k]['event_ns']
            if m!='none':
                v['T_A_vs_q0']=v['T_A']/scores[m]['q0']['T_A']
    return dict(profiling_coverage=observation,paired_client_checks=pairs,electrical=electrical,internal_gap_ns=gap,event_excess=len(excess),
                timing_usable=sound,capacities_warps=limits,results=scores,range_count=480,
                exact_tensor_count=d.INST*480,all_words=len(rows)*d.WORDS,
                continuous_verdict=None,causal_interpretation=False)
def main():
    if len(sys.argv)==1:
        print(enc(d.manifest()).decode())
        return
    need(len(sys.argv)==2,'supply one .json.gz device record')
    data=Path(sys.argv[1]).read_bytes();raw=gzip.decompress(data)
    doc=json.loads(raw)
    need(enc(doc)==raw,'canonical record')
    x=review_run(doc);x['source_sha256']=digest(data)
    print(enc(x).decode())
if __name__=='__main__':main()
