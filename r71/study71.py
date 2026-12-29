"""Independent range association, matched event and wall contrasts, and rank splits."""
from pathlib import Path
from collections import Counter
from statistics import median
import sys,json,gzip,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan71 as p, clients
from plan71 import enc,need,digest,columns,TAGS,MODES,d
def positive(x):return type(x) is int and 0<x<2**53
def counters(group,rec,rows):
    mode=group['mode']
    need(mode in MODES[1:] and len(rows)==16 and
         set(rec)==set('metrics raw dropped passes planned event_ns manual'.split()),'counter fields')
    names=['x%02d_%s_%d_%d'%(i,t,group['index'],i) for i,t in enumerate(group['tags'])]
    need(rec['manual'] is True and type(rec['dropped']) is type(rec['passes']) is int and
         rec['dropped']==0 and rec['passes']==1 and rec['metrics']==columns(mode),'one pass')
    need(rec['planned']==names and len(set(names))==len(rec['raw'])==16,'range count')
    need(rec['event_ns']==[v['event_ns'] for v in rows] and all(positive(x) for x in rec['event_ns']),'launch times')
    src={r['name']:r['counters'] for r in rec['raw'] if set(r)=={'name','counters'}}
    need(set(src)==set(names),'exact range names')
    observations=[]
    for i,label in enumerate(names):
        counts=src[label]
        need(len(counts)==len(mode) and all(type(n) in (int,float) and math.isfinite(n) and 0<=n<2**53 for n in counts),'counts')
        need(counts[0]>0,'elapsed')
        if 'T' in mode:
            need(counts[0]>=counts[1]>0 and counts[2]==d.INST,'active or tensor count')
        if 'R' in mode:need(counts[3]>0,'eligible')
        if 'W' in mode:need(counts[4]>=counts[3],'active warps')
        need(rows[i]['tag']==group['tags'][i] and rows[i]['index']==group['index'],'range association')
        observations.append(counts)
    return observations

def sum_counts(mode,records):
    c={k:math.fsum(v[k] for v in records) for k in mode} if mode!='off' else {}
    t=sum(v['event_ns'] for v in records)
    out=dict(event_ns=t,wall_ns=sum(v['wall_ns'] for v in records),n=len(records),
             event_TOPS=len(records)*d.OPS/(1000*t))
    if c:out.update(counts=c,E_per_SM_event_us=c['E']*1000/(170*t))
    if 'T' in c:
        out.update(T_A=c['T']/c['A'],A_E=c['A']/c['E'],T_E=c['T']/c['E'])
        need(math.isclose(out['T_A']*out['A_E']*out['E_per_SM_event_us']*170*32768/1e6,
             out['event_TOPS'],rel_tol=1e-12),'identity')
    if 'R' in c:
        out.update(R_A=c['R']/c['A'],R_T=c['R']/c['T'])
        k=mode[-1];out[k+'_A']=c[k]/c['A'];out[k+'_T']=c[k]/c['T']
        if k=='W':out['R_W']=c['R']/c[k]
    return out
def split(groups,mode):
    need(groups,'empty split')
    halves=[[],[]];gaps=[];positive=Counter();equal=Counter();ties=0
    for values in groups:
        need(len(values)==4,'fast/slow pairs')
        q=sorted(values,key=lambda r:r['event_ns'])
        ties+=int(q[1]['event_ns']==q[2]['event_ns'])
        s=[]
        for i in range(2):
            subset=q[2*i:2*i+2];halves[i].extend(subset)
            s.append(sum_counts(mode,subset))
        gaps.append(s[1]['event_ns']/s[0]['event_ns']-1)
        for key in s[0]:
            if key in ('n','counts'):continue
            positive[key]+=int(s[1][key]>s[0][key])
            equal[key]+=int(s[1][key]==s[0][key])
    return dict(cells=len(groups),cutoff_ties=ties,fast=sum_counts(mode,halves[0]),
                slow=sum_counts(mode,halves[1]),median_gap=median(gaps),
                slow_higher=dict(positive),equal=dict(equal))
def matches(rows,kind):
    before,mid,after=[sum(z[k][kind] for z in rows) for k in range(3)]
    guard=before+after
    return dict(n=len(rows),sum_ns=[before,mid,after],
         middle_ratio=2*mid/guard,drift_ratio=after/before,
         middle_TOPS=d.OPS*len(rows)/(1000*mid),
         outer_TOPS=d.OPS*len(rows)*2/(1000*guard),
         paired_median_delta_ns=median(q[1][kind]-(q[0][kind]+q[2][kind])/2 for q in rows),
         slower_both=sum(q[1][kind]>max(q[0][kind],q[2][kind]) for q in rows))
def analyse(spec,groups,rows):
    data={k:[] for k in MODES}
    for j,(g,cap) in enumerate(zip(spec['order'],groups,strict=True)):
        mode=g['mode'];r=rows[12+48*j:60+48*j]
        if mode=='off':
            need(cap is None,'off')
            counts=[[] for i in range(16)]
        else:counts=counters(g,cap,r[16:32])
        batch=[(r[i],dict(r[16+i],**(dict(zip(mode,counts[i],strict=True)) if mode!='off' else {})),r[i+32]) for i in range(16)]
        data[mode].extend(batch)
    stats={};flat=[];scored=[];baseline={}
    for mode,items in data.items():
        need(len(items)==96,'replications')
        by={};centers=[]
        for i in range(3,9):
            for t in TAGS:
                q=[u for u in items if u[1]['tag']==t and u[1]['index']==i]
                need(len(q)==4 and len({u[1]['slot']%4 for u in q})==4,'positions')
                flat.extend([[u[k] for u in q] for k in (0,2)])
                c=[u[1] for u in q]
                centers.append(c)
                if mode=='off':flat.append(c)
                else:scored.append(c)
        for kind in spec['endpoints']:
            y=matches(items,kind)
            parts={i:matches([u for u in items if u[1]['index']==i],kind)['middle_ratio'] for i in range(3,9)}
            if mode=='off':baseline[kind]=[y['middle_ratio'],parts]
            base,per=baseline[kind]
            adj=[parts[i]/per[i] for i in parts]
            y.update(adjusted=y['middle_ratio']/base,per_input=list(parts.values()),adjusted_per_input=adj,
                     greater_than_off=sum(a>1 for a in adj),median_adjusted=median(adj))
            by[kind]=y
        stats[mode]=dict(contrast=by,ranked=split(centers,mode),
             pooled=sum_counts(mode,[v[1] for v in items]),
             by_kernel={t:dict(contrast=matches([v for v in items if v[1]['tag']==t],'event_ns'),
             pooled=sum_counts(mode,[v[1] for v in items if v[1]['tag']==t])) for t in TAGS})
    need(len(flat)==312 and len(scored)==120,'disjoint strata')
    return dict(by_mode=stats,plain=split(flat,'off'),profiled=split(scored,'E'),
                common_T=split([c for c in scored if 'T' in c[0]],'EAT'))
def review_run(doc):
    need(set(doc)==set('client_checks complete code plan host_sizes device_sizes availability_bytes rows groups samples checkpoints rechecks seen final_check after_release end_ns device_capacity'.split()),'device record')
    spec=p.schema()
    need(doc['complete'] is True and doc['code']==p.sources() and doc['plan']==digest(enc(spec)),'program')
    for key in ['host_sizes','device_sizes']:
        x=doc[key]
        need(set(x)==set(MODES[1:]) and all(positive(b) for b in x.values()),'counter configuration')
    need(positive(doc['availability_bytes']) and doc['availability_bytes']<2**24,'availability')
    limits=d.capacity(spec,doc['device_capacity'])
    rows=doc['rows']
    need(len(rows)==1740 and len(doc['groups'])==36,'volume')
    order=p.order(spec)
    last=0;excess=[]
    for v,label in zip(rows,order,strict=True):
        need(set(v)==set('phase index slot tag words errors boundaries include_start begin_ns end_ns checked_ns wall_ns event_ns'.split()),'row')
        need(all(type(x) is int and 0<=x<2**53 for k,x in v.items() if k not in ('phase','tag','boundaries')),'row type')
        need(tuple(v[k] for k in ('phase','index','slot','tag'))==label,'planned order')
        need(v['words']==d.WORDS and v['boundaries'] is True and v['errors']==0,'output')
        a,b,c,e=[v[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need(last<a<b<c<e and a<100*10**9 and 0<c-b==v['wall_ns']<1400*10**6 and
             0<v['event_ns']<1200*10**6,'timing')
        if 999*v['event_ns']-2000000>1000*v['wall_ns']:excess.append(v['begin_ns'])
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
    results=analyse(spec,doc['groups'],rows)
    return dict(coverage=observation,paired_client_checks=pairs,electrical=electrical,internal_gap_ns=gap,
         event_excess=len(excess),timing_usable=sound,capacities_warps=limits,results=results,
         range_count=480,exact_tensor_ranges=384,exact_tensor_count=d.INST*384,words=len(rows)*d.WORDS,
         continuous_verdict=None,causal_interpretation=False)
def audit(blob):
    raw=gzip.decompress(blob);doc=json.loads(raw)
    need(enc(doc)==raw,'canonical')
    res=review_run(doc)
    res['source_sha256']=digest(blob)
    return res
if __name__=='__main__':
    need(len(sys.argv)==2,'supply .json.gz')
    print(enc(audit(Path(sys.argv[1]).read_bytes())).decode())
