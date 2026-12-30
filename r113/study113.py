"""Verify paired controls, ordered intermediate reads and one held-out nomination."""
from pathlib import Path
import sys,json,gzip,base64
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan113 as p,assess113 as scores,clients,paired78,verify105
from plan113 import d,enc,digest,need,MODES,TAGS,TIMES
from study71 import positive,counters,sum_counts
def assignments(doc):
    rows=doc['rows'];draws=doc['draws']
    need(type(draws) is list and len(draws)==576,'all choices')
    flags=[]
    for j,r in enumerate(draws):
        index=p.DRAW+j
        need(type(r) is list and len(r)==3 and all(type(k) is int for k in r),'timestamp')
        a,value,b=r
        need(value in (0,1) and rows[index-1]['checked_ns']<a<=b<rows[index]['include_start'],'late assignment')
        flags.append(value)
    start,labels,end=doc['nominated']
    need(positive(start) and positive(end) and rows[p.DRAW-1]['checked_ns']<start<=end<draws[0][0],'decision')
    expected=p.select(rows[p.FIRST:p.DRAW])
    need(labels==expected,'nominations')
    return expected,flags

def check_row(v,label,spec,last):
    need(set(v)==set('phase index slot tag grid nt submit_ns submitted_ns inside_ns launches words errors boundaries include_start begin_ns end_ns checked_ns wall_ns event_ns reads copied reference'.split()),'row')
    need(all(type(x) is int and 0<=x<2**53 for k,x in v.items() if k not in ('phase','tag','boundaries','reference')),'row type')
    need(tuple(v[k] for k in ('phase','index','slot','tag'))==label,'planned order')
    need(v['words']==d.WORDS and v['boundaries'] is True and v['errors']==0,'output')
    a,b,c,e=[v[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
    need([v['reads'],v['copied'],v['reference']]==p.expected(v['index'],v['tag']),'prefix proof')
    arm=spec['arms'][p.KEYS[v['tag']]]
    need((v['grid'],v['nt'])==(arm['grid'],arm['nt']) and b<=v['submit_ns']<v['submitted_ns']<=c and
        v['inside_ns']==c-v['submit_ns'] and v['launches']==len(p.sequence(v['index'],v['tag'])),'launch')
    need(last<a<b<c<e<116*10**9 and a<111*10**9 and 0<c-b==v['wall_ns']<1400*10**6 and
         0<v['event_ns']<1200*10**6,'timing')
    return e
def receipt(rows,spec):
    out={}
    for phase in ('layout','warm','plain','draw','profiled'):
        x=[v for v in rows if v['phase']==phase]
        begin=x[0]['include_start'];finish=x[-1]['checked_ns']
        out[phase]=dict(results=len(x),launches=sum(r['launches'] for r in x),
            host_submit=sum(r['submitted_ns']-r['submit_ns'] for r in x),checked_span=finish-begin,
            by_tag={k:sum(1 for row in x if row['tag']==k) for k in TAGS})
    out['all_launches']=sum(v['launches'] for v in rows)
    out['complete_jobs']=len(rows)-8
    out['copies']=sum(v['reads'] for v in rows)
    out['prefix_and_guard_bytes']=sum(v['copied'] for v in rows)
    out['intermediate_words']=sum(p.FOLD.get(v['tag'],0)*d.WORDS for v in rows if v['index'])
    need(4*out['intermediate_words']+sum(30*2*p.taps.PAD for v in rows if v['index'] and v['tag'] in p.NEW)
         ==out['prefix_and_guard_bytes'],'all bytes')
    out['checked_words']=len(rows)*d.WORDS
    return out
def verify_timing(doc,spec):
    rows=doc['rows'];groups=doc['groups']
    need(type(rows) is list and len(rows)==p.END and len(groups)==6,'record count')
    selected,bits=assignments(doc)
    last=0;excess=[]
    for v,label in zip(rows,p.order(selected,bits),strict=True):
        last=check_row(v,label,spec,last)
        if 999*v['event_ns']-2000000>1000*v['wall_ns']:excess.append(v['begin_ns'])
    counts={t:[] for t in TAGS}
    for j,(group,sample) in enumerate(zip(spec['order'],groups,strict=True)):
        off=p.PROFILE+16*j
        part=rows[off:off+16]
        values=counters(group,sample,part)
        for v,c in zip(part,values,strict=True):
            need(all(positive(x) or type(x) is float and 0<x<2**53 and x.is_integer() for x in c),'integer events')
            counts[v['tag']].append(dict(v,**dict(zip('EATRW',c,strict=True))))
    for t in TAGS:
        need(len(counts[t])==12,'hardware references')
    return {k:sum_counts('EATRW',v) for k,v in counts.items()},excess
def review_run(doc):
    need(set(doc)==set('validation proof_capacity verified_inputs nominated paired_queries draws client_checks complete code plan host_sizes device_sizes availability_bytes rows groups samples checkpoints rechecks seen final_check after_release end_ns device_capacity'.split()),'device record')
    raw=base64.b64decode(doc['validation'],validate=True)
    validation=verify105.audit(raw)
    need(json.loads(gzip.decompress(raw))['device_capacity']==doc['proof_capacity']==doc['device_capacity'],'capacity match')
    spec=p.schema()
    need(doc['complete'] is True and doc['code']==p.code() and doc['plan']==digest(enc(spec)),'program')
    for key in ['host_sizes','device_sizes']:
        x=doc[key]
        need(set(x)==set(MODES[1:]) and all(positive(b) for b in x.values()),'counter configuration')
    need(positive(doc['availability_bytes']) and doc['availability_bytes']<2**24,'availability')
    limits=p.val.capacity(spec,doc['device_capacity'])
    need(type(doc['verified_inputs']) is int and doc['verified_inputs']==18,'read back inputs')
    summary,excess=verify_timing(doc,spec)
    rows=doc['rows']
    sys.path.insert(0,str(d.base/'r61'))
    import review
    observation=review.meter(doc,rows,first=p.FIRST,required=('plain','draw','profiled'))
    pairs=clients.sequence(doc)
    need(all(t['W']>0 for t in doc['samples']) and all(q['W']>0 for r in doc['rechecks'] for q in r[3:]),'recheck power')
    d.pin(d.base/'r64/power_interval.py','194d398170336292bae73f7e7b29e56d32fc6be0e77d3cc31d678f1f00f6c7e5')
    sys.path.insert(0,str(d.base/'r64'))
    import power_interval
    electrical=power_interval.compare(doc['samples'],rows[p.FIRST]['include_start'],rows[-1]['checked_ns'])
    times=doc['samples'][12:-1]
    gap=max(b['e1_ns']-a['e0_ns'] for a,b in zip(times,times[1:]))
    # Eligibility for comparisons is separate from any performance decision.
    sound=not excess and gap<=10**9 and electrical['consistent'] is True and electrical['enough_coverage'] is True
    results=scores.analyze(rows[p.FIRST:p.DRAW],rows[p.DRAW:p.PROFILE],sound)
    by_stage=receipt(rows,spec)
    return dict(validation=validation,coverage=observation,capacity_blocks=doc['device_capacity'],dual=paired78.verify(doc),paired_client_checks=pairs,
        electrical=electrical,internal_gap_ns=gap,event_excess=len(excess),timing_usable=sound,
        capacities_warps=limits,results=results,counters=summary,receipt=by_stage,range_count=96,exact_tensor_ranges=96,
        exact_tensor_count=d.INST*96,words=len(rows)*d.WORDS,scale_checked_words=8*d.WORDS,
        continuous_verdict=None,causal_interpretation=False,independent_randomness_verified=False)
def audit(blob):
    raw=gzip.decompress(blob);doc=json.loads(raw)
    need(enc(doc)==raw,'canonical')
    res=review_run(doc)
    res['source_sha256']=digest(blob)
    return res
if __name__=='__main__':
    need(len(sys.argv)==2,'supply .json.gz')
    print(enc(audit(Path(sys.argv[1]).read_bytes())).decode())