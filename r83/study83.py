"""Independent counter association and equal-weight matched comparisons."""
from pathlib import Path
from collections import Counter
from statistics import median
import sys,json,gzip,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan83 as p, clients,paired78
from plan83 import enc,need,digest,columns,TAGS,MODES,d,SIZES
from study71 import positive,counters,sum_counts
from fractions import Fraction as F
def check_caps(doc,spec):
    cap=doc['capacity'];original=doc['device_capacity']
    need(set(cap)=={'64','128','256'} and set(original)==set(TAGS),'reported capacity')
    need(all(type(x) is int for x in original.values()),'original capacity')
    out={}
    for n in SIZES:
        key=str(n)
        need(set(cap[key])==set(TAGS),'layout')
        out[key]={}
        for t in TAGS:
            x=cap[key][t];blocks,threads=p.shape(t,n)
            regs=spec['arms'][t]['reg']
            need(type(x) is int and blocks<=170*x and 0<x*threads<=1536 and
                 regs*x*threads<=65536,'one-wave eligibility')
            if t in p.BASE:need(x==(3 if t=='q0' else 6),'baseline capacity')
            out[key][t]=x*threads//32
    need(original==cap['256'],'same image')
    return out
def stats(rows,key):
    need(len(rows)==48,'arm trials')
    out=dict(ns=sum(q[key] for q in rows),n=len(rows))
    out['TOPS']=d.OPS*len(rows)/(1000*out['ns'])
    for axis,levels in [('index',range(3,9)),('row',range(8)),('column',range(8)),('rank',range(3))]:
        from_bins=[[q for q in rows if q[axis]==i] for i in levels]
        need(all(len(u)*len(levels)==len(rows) for u in from_bins),'balanced '+axis)
        out[axis]=[sum(x[key] for x in group) for group in from_bins]
        need(sum(out[axis])==out['ns'],'partitions')
    return out
def ratio(a,b,rule):
    relative=F(b['ns'],a['ns'])
    wins={};omit={}
    for key in rule['axes']:
        bins=list(zip(a[key],b[key],strict=True))
        wins[key]=sum(x<y for x,y in bins)
        omit[key]=min(F(b['ns']-y,a['ns']-x) for x,y in bins)
    ok=relative>=F(rule['min_ratio']) and F(d.OPS*a['n'],1000*a['ns'])>=F(rule['min_TOPS']) and (
        wins['index']>=rule['min_inputs'] and min(omit.values())>1)
    return dict(ratio=float(relative),wins=wins,omit_min={k:float(q) for k,q in omit.items()},gate=ok)
def contrast(spec,plain):
    pairs=[(k,t) for k in p.NEW for t in p.BASE]+[
        ('c8x64','q0'),('m2h','m2l'),('m4h','m4l'),('m2e','m2h'),('m4e','m4h')]
    out={}
    for key in spec['clocks']:
        t={k:stats([q for q in plain if q['tag']==k],key) for k in TAGS}
        delta={a+'_'+b:ratio(t[a],t[b],spec['advance']) for a,b in pairs}
        out[key]=dict(summary=t,compare=delta)
    return out
def analyse(spec,records,rows,sound):
    plain={n:[] for n in SIZES}
    sampled={n:{k:[] for k in TAGS} for n in SIZES}
    start=72;z=0
    for group in spec['order']:
        count=len(group['tags'])
        part=rows[start:start+count];start+=count
        nt=group['nt']
        if group['mode']=='off':
            plain[nt].extend(dict(r,row=j//8,column=j%8,rank=group['rank']) for j,r in enumerate(part))
        else:
            values=counters(group,records[z],part);z+=1
            for r,c in zip(part,values,strict=True):
                sampled[nt][r['tag']].append(dict(r,**dict(zip('EATRW',c,strict=True))))
    need(z==len(records)==18 and start==len(rows)==1512,'volumes')
    timing={};observed={};advance=[];legacy=[];history={}
    for n in SIZES:
        need(len(plain[n])==384 and all(len(v)==12 for v in sampled[n].values()),'by size')
        table=contrast(spec,plain[n]);timing[str(n)]=table
        observed[str(n)]={t:sum_counts('EATRW',r) for t,r in sampled[n].items()}
        history[str(n)]=p.score87.check(plain[n])
        if sound:
            for k in p.NEW:
                if all(table[c]['compare'][k+'_'+b]['gate'] for c in spec['clocks'] for b in p.BASE):
                    legacy.append([k,n])
                    if k in history[str(n)]['eligible']:advance.append([k,n])
    return dict(timing=timing,counters=observed,candidates=advance,raw_candidates=legacy,history=history)
def review_run(doc):
    need(set(doc)==set('verified_inputs paired_queries capacity client_checks complete code plan host_sizes device_sizes availability_bytes rows groups samples checkpoints rechecks seen final_check after_release end_ns device_capacity'.split()),'device record')
    spec=p.schema()
    need(doc['complete'] is True and doc['code']==p.sources() and doc['plan']==digest(enc(spec)),'program')
    for key in ['host_sizes','device_sizes']:
        x=doc[key]
        need(set(x)==set(MODES[1:]) and all(positive(b) for b in x.values()),'counter configuration')
    need(positive(doc['availability_bytes']) and doc['availability_bytes']<2**24,'availability')
    limits=check_caps(doc,spec)
    need(doc['verified_inputs']==18,'panel readback')
    rows=doc['rows']
    need(len(rows)==1512 and len(doc['groups'])==18,'volume')
    order=p.schedule(spec)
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
    sys.path.insert(0,str(d.base/'r61'))
    import review
    observation=review.meter(doc,rows,first=72,required=('plain','profiled'))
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
         range_count=288,exact_tensor_ranges=288,exact_tensor_count=d.INST*288,words=len(rows)*d.WORDS,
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
