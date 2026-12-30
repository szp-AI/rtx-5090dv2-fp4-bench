"""Verify work, late assignments, complete sampling and all time measures."""
from pathlib import Path
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan101 as p,effects101 as scores,clients,paired78,base64,verify101
from plan101 import d,enc,digest,need,MODES,PAIRS,TAGS,TIMES
from study71 import positive,counters,sum_counts
def assignments(doc):
    rows=doc['rows'];draws=doc['draws']
    need(type(draws) is list and len(draws)==1728,'all choices')
    flags=[]
    for j,r in enumerate(draws):
        i,slot=divmod(j,288)
        index=24+352*i+64+slot
        need(type(r) is list and len(r)==3 and all(type(k) is int for k in r),'timestamp')
        begin,value,end=r
        need(value in (0,1) and rows[index-1]['checked_ns']<begin<=end<rows[index]['include_start'],'late assignment')
        flags.append(value)
    return flags
def verify_timing(doc,spec):
    rows=doc['rows'];groups=doc['groups']
    need(type(rows) is list and len(rows)==2232 and len(groups)==6,'record count')
    bits=assignments(doc)
    order=p.order(bits)
    last=0;excess=[]
    for v,label in zip(rows,order,strict=True):
        need(set(v)==set('phase index slot tag grid nt submit_ns inside_ns words errors boundaries include_start begin_ns end_ns checked_ns wall_ns event_ns'.split()),'row')
        need(all(type(x) is int and 0<=x<2**53 for k,x in v.items() if k not in ('phase','tag','boundaries')),'row type')
        need(tuple(v[k] for k in ('phase','index','slot','tag'))==label,'planned order')
        need(v['words']==d.WORDS and v['boundaries'] is True and v['errors']==0,'output')
        a,b,c,e=[v[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need((v['grid'],v['nt'])==(spec['arms'][v['tag']]['grid'],spec['arms'][v['tag']]['nt']) and b<=v['submit_ns']<c and v['inside_ns']==c-v['submit_ns'],'launch')
        need(last<a<b<c<e and a<111*10**9 and 0<c-b==v['wall_ns']<1400*10**6 and
             0<v['event_ns']<1200*10**6,'timing')
        if 999*v['event_ns']-2000000>1000*v['wall_ns']:excess.append(v['begin_ns'])
        last=e
    counts={t:[] for t in TAGS}
    for j,(group,sample) in enumerate(zip(spec['order'],groups,strict=True)):
        part=rows[2136+16*j:2152+16*j]
        values=counters(group,sample,part)
        for v,c in zip(part,values,strict=True):
            need(all(positive(x) or type(x) is float and x>0 and x.is_integer() for x in c),'integer events')
            counts[v['tag']].append(dict(v,**dict(zip('EATRW',c,strict=True))))
    need(all(len(items)==12 for items in counts.values()),'hardware references')
    return {k:sum_counts('EATRW',v) for k,v in counts.items()},excess
def review_run(doc):
    need(set(doc)==set('validation proof_capacity verified_inputs paired_queries draws client_checks complete code plan host_sizes device_sizes availability_bytes rows groups samples checkpoints rechecks seen final_check after_release end_ns device_capacity'.split()),'device record')
    raw=base64.b64decode(doc['validation'],validate=True)
    validation=verify101.audit(raw)
    need(json.loads(gzip.decompress(raw))['device_capacity']==doc['proof_capacity']==doc['device_capacity'],'capacity match')
    p.capacity(p.proof(),doc['proof_capacity'])
    spec=p.schema()
    need(doc['complete'] is True and doc['code']==p.source() and doc['plan']==digest(enc(spec)),'program')
    for key in ['host_sizes','device_sizes']:
        x=doc[key]
        need(set(x)==set(MODES[1:]) and all(positive(b) for b in x.values()),'counter configuration')
    need(positive(doc['availability_bytes']) and doc['availability_bytes']<2**24,'availability')
    limits=p.capacity(spec,doc['device_capacity'])
    need(type(doc['verified_inputs']) is int and doc['verified_inputs']==18,'read back inputs')
    summary,excess=verify_timing(doc,spec)
    rows=doc['rows']
    sys.path.insert(0,str(d.base/'r61'))
    import review
    observation=review.meter(doc,rows,first=24,required=('plain','draw','profiled'))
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
    results=scores.analyze(rows[24:2136],sound)
    return dict(validation=validation,coverage=observation,capacity_blocks=doc['device_capacity'],dual=paired78.verify(doc),paired_client_checks=pairs,
        electrical=electrical,internal_gap_ns=gap,event_excess=len(excess),timing_usable=sound,
        capacities_warps=limits,results=results,counters=summary,range_count=96,exact_tensor_ranges=96,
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
