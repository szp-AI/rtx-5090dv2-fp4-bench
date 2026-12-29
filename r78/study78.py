"""Independent range association, matched event and wall contrasts, and rank splits."""
from pathlib import Path
from collections import Counter
from statistics import median
import sys,json,gzip,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan78 as p, clients,paired78
from plan78 import enc,need,digest,columns,TAGS,MODES,d
from study71 import positive,counters,sum_counts
from fractions import Fraction as F
def check_caps(doc):
    need(doc['device_capacity']=={'q0':3,p.BASE:6} and doc['capacity']==p.LIMITS,'capacity')
    need(all(type(v) is int for k in ('device_capacity','capacity') for v in doc[k].values()),'capacity type')
    return {k:v*(4 if k=='q0' else 8) for k,v in p.LIMITS.items()}
def performance(spec,flat,sound):
    tables={}
    slices={'plain':lambda q:q['phase']=='plain','profiled':lambda q:q['phase']=='profiled',
        'no_collection':lambda q:q['mode']=='off','matched_center':lambda q:q['mode']=='off' and q['side']==1,
        'flanks':lambda q:q['mode']!='off' and q['side']!=1}
    for name,accept in slices.items():
        rows=[q for q in flat if accept(q)]
        grouped={k:[q for q in rows if q['tag']==k] for k in TAGS}
        need(all(len(v)==len(rows)//4 for v in grouped.values()),'treatment count')
        clocks={}
        for key in spec['clocks']:
            stats={}
            for tag,q in grouped.items():
                def axis(k,n,lo):
                    data=[sum(r[key] for r in q if r[k]==i) for i in range(lo,lo+n)]
                    need(all(data),'strata')
                    return data
                ns=sum(r[key] for r in q)
                stats[tag]=dict(ns=ns,TOPS=d.OPS*len(q)/(1000*ns),n=len(q),inputs=axis('index',6,3),
                    slots=axis('slot',16,0),turns=axis('turn',4,0))
            compares={}
            for t,ref in [('level','free'),('half','level'),('half','free')]+[(k,'q0') for k in TAGS[1:]]:
                x=stats[t];y=stats[ref]
                ratio=F(y['ns'],x['ns'])
                wins=[];margin=[]
                for z in ('inputs','slots','turns'):
                    pairs=list(zip(x[z],y[z],strict=True))
                    wins.append(sum(q<baseline for q,baseline in pairs))
                    margin.append(min(F(y['ns']-j,x['ns']-i) for i,j in pairs))
                permit=(ratio>=F('1.02244') and F(d.OPS*x['n'],1000*x['ns'])>=F('2311.7824')
                     and wins[0]>=5 and wins[2]==4 and min(margin)>1)
                compares[t+'_'+ref]=dict(ratio=float(ratio),wins=wins,omit_min=list(map(float,margin)),gate=permit)
            clocks[key]=dict(metrics=stats,compare=compares)
        tables[name]=clocks
    advance=[]
    if sound:
        for t in TAGS[1:]:
            if all(tables[k][key]['compare'][t+'_q0']['gate'] for k in ('plain','no_collection')
                  for key in spec['clocks']):advance.append(t)
    return tables,advance
def analyse(spec,groups,rows,sound):
    metrics={t:[] for t in TAGS};flat=[];matched=[]
    for j,(g,profile) in enumerate(zip(spec['order'],groups,strict=True)):
        batch=rows[12+48*j:60+48*j];mid=batch[16:32]
        for side in range(3):
            for v in batch[side*16:16+16*side]:
                flat.append(dict(v,mode=g['mode'],turn=g['turn'],side=side))
        if g['mode']=='off':need(profile is None,'no counters')
        else:
            h=counters(g,profile,mid)
            for r,data in zip(mid,h,strict=True):
                metrics[r['tag']].append(dict(r,**dict(zip('EATRW',data,strict=True))))
        for i,t in enumerate(g['tags']):
            matched.append([g['mode'],t,batch[i],batch[i+16],batch[i+32]])
    need(len(flat)==2304 and len(matched)==768 and all(len(v)==96 for v in metrics.values()),'volume')
    tables,advance=performance(spec,flat,sound)
    observed={k:sum_counts('EATRW',v) for k,v in metrics.items()}
    # Compare the middle to unprofiled neighbors and divide by that same ratio with collection off.
    overhead={}
    for t in TAGS:
        overhead[t]={}
        for key in spec['clocks']:
            rates=[]
            for m in MODES:
                q=[(a[key],b[key],c[key]) for mode,tag,a,b,c in matched if mode==m and tag==t]
                need(len(q)==96,'center count')
                left,mid,right=map(sum,zip(*q))
                rates.append(F(2*mid,left+right))
            overhead[t][key]=dict(off=float(rates[0]),on=float(rates[1]),adjusted=float(rates[1]/rates[0]))
    return dict(timing=tables,candidates=advance,observed=observed,overhead=overhead)
def review_run(doc):
    need(set(doc)==set('verified_inputs paired_queries capacity client_checks complete code plan host_sizes device_sizes availability_bytes rows groups samples checkpoints rechecks seen final_check after_release end_ns device_capacity'.split()),'device record')
    spec=p.schema()
    need(doc['complete'] is True and doc['code']==p.sources() and doc['plan']==digest(enc(spec)),'program')
    for key in ['host_sizes','device_sizes']:
        x=doc[key]
        need(set(x)==set(MODES[1:]) and all(positive(b) for b in x.values()),'counter configuration')
    need(positive(doc['availability_bytes']) and doc['availability_bytes']<2**24,'availability')
    limits=check_caps(doc)
    need(doc['verified_inputs']==18,'panel readback')
    rows=doc['rows']
    need(len(rows)==2316 and len(doc['groups'])==48,'volume')
    order=p.schedule(spec)
    last=0;excess=[]
    for v,label in zip(rows,order,strict=True):
        need(set(v)==set('phase index slot tag shared submit_ns inside_ns words errors boundaries include_start begin_ns end_ns checked_ns wall_ns event_ns'.split()),'row')
        need(all(type(x) is int and 0<=x<2**53 for k,x in v.items() if k not in ('phase','tag','boundaries')),'row type')
        need(tuple(v[k] for k in ('phase','index','slot','tag'))==label,'planned order')
        need(v['words']==d.WORDS and v['boundaries'] is True and v['errors']==0,'output')
        a,b,c,e=[v[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need(v['shared']==p.SETTINGS[v['tag']] and b<=v['submit_ns']<c and v['inside_ns']==c-v['submit_ns'],'launch')
        need(last<a<b<c<e and a<111*10**9 and 0<c-b==v['wall_ns']<1400*10**6 and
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
    sound=not excess and gap<=10**9 and electrical['consistent'] is True and electrical['enough_coverage'] is True
    results=analyse(spec,doc['groups'],rows,sound)
    return dict(coverage=observation,capacity_blocks=doc['capacity'],dual=paired78.verify(doc),paired_client_checks=pairs,electrical=electrical,internal_gap_ns=gap,
         event_excess=len(excess),timing_usable=sound,capacities_warps=limits,results=results,
         range_count=384,exact_tensor_ranges=384,exact_tensor_count=d.INST*384,words=len(rows)*d.WORDS,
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
