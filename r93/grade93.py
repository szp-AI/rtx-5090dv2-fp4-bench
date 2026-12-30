"""Grade one held-out capture against the frozen screen and fixed precedence."""
from pathlib import Path
import json,sys,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan93 as x
from plan93 import TAGS,WIDTHS,TIMES,STAGES,need,enc,digest,study,m,z
p=x.a
d=p.d
clients=study.clients
paired78=study.paired78
def matched(arm,width,rows):
    need(len(rows)==2592,'trials')
    keys='phase index width slot tag'.split()
    order=list(x.scheduled('matched',arm,width,[]))[72:]
    for row,ids in zip(rows,order,strict=True):
        need(tuple(row[k] for k in keys)==ids,'matched positions')
    results={}
    common=set(range(3,9))
    for b in TAGS[:2]:
        results[b]={}
        for field in TIMES:
            out=[]
            for i in range(6):
                diffs=[]
                for r in range(6):
                    start=(6*i+r)*72
                    blocks=[rows[j:j+24] for j in range(start,start+72,24)]
                    score={q[-1]['tag']:m.contrast([v[field] for v in q]) for q in blocks}
                    need(set(score)=={arm,*TAGS[:2]},'end labels')
                    diffs.append(score[b]-score[arm])
                limits=m.limits(diffs)
                ok=limits[0]>=650000 and min(limits[1:])>0
                if not ok:common.discard(i+3)
                out.append(dict(index=i+3,limits_ns=limits,scaled_by_25=diffs,passes=ok))
            results[b][field]=out
    return dict(arm=arm,width=width,comparison=results,common=sorted(common),passes=len(common)>=5)
def allocation(doc,stage):
    draws=doc['draws'];rows=doc['rows']
    need(type(draws) is list and len(draws)==(288 if stage=='drawn' else 0),'all draws')
    flags=[]
    for j,v in enumerate(draws):
        need(type(v) is list and len(v)==3 and all(type(k) is int for k in v),'draw')
        begin,flag,after=v
        index=72+9*j
        need(flag in (0,1) and rows[index+7]['checked_ns']<begin<=after<rows[index+8]['include_start'],'late assignment')
        flags.append(flag)
    return flags
def timing(doc,stage,arm,width):
    rows=doc['rows']
    need(arm in TAGS[2:] and type(width) is int and width in WIDTHS and stage in STAGES,'combination')
    need(type(rows) is list and len(rows)==2664,'volume')
    bits=allocation(doc,stage)
    order=x.scheduled(stage,arm,width,bits)
    last=0;excess=[]
    for v,label in zip(rows,order,strict=True):
        need(set(v)==set('phase index slot tag width grid nt submit_ns inside_ns words errors boundaries include_start begin_ns end_ns checked_ns wall_ns event_ns'.split()),'row')
        need(all(type(x) is int and 0<=x<2**53 for k,x in v.items() if k not in ('phase','tag','boundaries')),'row type')
        need(tuple(v[k] for k in ('phase','index','width','slot','tag'))==label,'planned order')
        need(v['words']==d.WORDS and v['boundaries'] is True and v['errors']==0,'output')
        a,b,c,e=[v[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need((v['grid'],v['nt'])==p.shape(v['tag'],v['width']) and b<=v['submit_ns']<c and v['inside_ns']==c-v['submit_ns'],'launch')
        need(last<a<b<c<e and a<111*10**9 and 0<c-b==v['wall_ns']<1400*10**6 and
             0<v['event_ns']<1200*10**6,'timing')
        if 999*v['event_ns']-2000000>1000*v['wall_ns']:excess.append(v['begin_ns'])
        last=e
    tests=matched(arm,width,rows[72:]) if stage=='matched' else z.evaluate(arm,width,rows[72:],bits)
    return tests,excess
def review_run(doc,stage,screen,selection,previous):
    need(set(doc)==set('stage arm width screen previous draws verified_inputs paired_queries capacity client_checks complete code plan rows samples checkpoints rechecks seen final_check after_release end_ns device_capacity'.split()),'device record')
    arm,width=selection
    need(doc['complete'] is True and doc['stage']==stage and doc['screen']==screen and doc['previous']==previous,'precedence')
    need(doc['code']==x.identity() and doc['plan']==digest(enc(x.protocol())),'program')
    need(doc['arm']==arm and type(doc['width']) is int and doc['width']==width,'selected candidate')
    need(type(doc['verified_inputs']) is int and doc['verified_inputs']==18,'panel readback')
    limits=study.check_caps(doc,p.schema())
    tests,excess=timing(doc,stage,arm,width)
    rows=doc['rows']
    sys.path.insert(0,str(d.base/'r61'))
    import review
    observation=review.meter(doc,rows,first=72,required=(stage,))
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
    return dict(coverage=observation,capacity_blocks=doc['capacity'],dual=paired78.verify(doc),paired_client_checks=pairs,
        electrical=electrical,internal_gap_ns=gap,event_excess=len(excess),timing_usable=sound,
        capacities_warps=limits,results=tests,words=len(rows)*d.WORDS,passes=sound and tests['passes'],
        confidence_from_file=False,continuous_verdict=None,causal_interpretation=False)
def audit(blob,stage,screen,selection,previous):
    raw=gzip.decompress(blob);doc=json.loads(raw)
    need(enc(doc)==raw,'canonical')
    res=review_run(doc,stage,screen,selection,previous)
    return dict(source_sha256=digest(blob),screen=screen,previous=previous,stage=stage,**res)
def chain(source,files):
    need(len(files)<=2,'at most two stages')
    selection=x.winner(source);screen=digest(source)
    prev=None
    out=[]
    for stage,blob in zip(STAGES,files):
        if out:need(out[-1]['passes'],'matched contrast required')
        row=audit(blob,stage,screen,selection,prev)
        prev=row['source_sha256']
        out.append(row)
    return dict(ranked_first=list(selection),screen=screen,stages=out,
        eligible_long=len(out)==2 and all(t['passes'] for t in out),new_speed_claim=False)
if __name__=='__main__':
    need(2<=len(sys.argv)<=4,'screen.gz [matched.gz [drawn.gz]]')
    print(enc(chain(Path(sys.argv[1]).read_bytes(),[Path(v).read_bytes() for v in sys.argv[2:]])).decode())
