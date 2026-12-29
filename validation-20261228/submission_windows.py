"""Can initial no-submission pauses explain the deficit? No pool attribution.
Each observed job is known to integer seconds. Only use accepted replies backed
by a local cumulative counter. Arrival and estimated submission stay distinct.
"""
import sys,json,argparse
from collections import Counter
from bisect import bisect_left,bisect_right
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from stream_protocol import read,save,sha,encode,number,need
import prl_review as r,job_coverage as jc,prl_headroom as h
MODE='job-submission-envelopes-1'
HORIZON=64
TESTS=[0,1,2,4]
TRIALS=[12240,15828,20000]
def supports(log,L,R):
    return sorted((t-L,lat) for v in log.supported for t,k,lat,_ in v['outcomes'] if L<t<=R)
def paired(log,L,R):
    """Compare equal non-overlapping six-second bands. No independence claim."""
    before=after=submitted=more=less=both=neither=valid=observed=0
    for v in log.supported:
        a,b=max(v['first'],L),min(v['last'],R)
        stamps=v['jobs']
        receipts=v['outcomes']
        times=[t for t,_,_,_ in receipts]
        for i,t in enumerate(stamps):
            if t-20<a or t+20>b or (i and stamps[i-1]>=t-20) or (i+1<len(stamps) and stamps[i+1]<=t+20):continue
            valid+=1
            l=bisect_left(times,t-4)-bisect_left(times,t-10)
            lo=bisect_left(times,t+4);hi=bisect_left(times,t+10)
            q=hi-lo
            cnt=sum((s-t-2)*1000>lat and (s-t+2)*1000-lat<=12000 for s,_,lat,_ in receipts[lo:hi])
            submitted+=cnt;observed+=cnt>0
            before+=l;after+=q;more+=q>l;less+=q<l
            both+=bool(l and q);neither+=not (l or q)
    return dict(jobs=valid,seconds=valid*6,before=before,after=after,after_in_12s=submitted,
                jobs_with_submit=observed,both=both,neither=neither,more=more,less=less)
def cap(jobs,receipts,length,error):
    """Split at each logged job second and include a hypothetical carry-in.
    The true pause may start anywhere in [j,j+1), so allowance is D+1.
    Submission estimate at logged reply t lies between t-error-lat and
    t+1+error-lat. The extra endpoint is rounded UP to a whole second.
    A pause cannot contain an actual submission under this hypothesis.
    """
    need(number(length) and length>0 and jobs==sorted(jobs) and
         all(number(x) and 0<x<=length for x in jobs) and
         receipts==sorted(receipts) and all(number(t) and 0<t<=length and number(d) for t,d in receipts)
         and number(error),'window inputs')
    stops=[0,*jobs,length];idx=0;cut=0;kept=0;hist=Counter()
    for a,b in zip(stops,stops[1:]):
        limit=b
        while idx<len(receipts) and receipts[idx][0]<=b:
            t,ms=receipts[idx];idx+=1
            if (t-a-1-error)*1000>=ms:
                limit=min(limit,t+1+error-ms//1000)
        need(a<=limit<=b,'censored duration')
        cut+=limit<b;kept+=limit-a
        hist[min(limit-a,HORIZON)]+=1
    n=sum(hist.values());line=[]
    for k in range(HORIZON):
        n-=hist[k];line.append(n)
    return dict(reduced=cut,remaining_s=kept,curve=line)
def figures(q,base):
    day=h.get(base['day'])
    need(day['seconds']==r.DAY and q['confirmed']==day['accepted']-day['unconfirmed']
         and set(q['bounds'])==set(map(str,TESTS)),'exposure')
    s=q['pair'];n=s['jobs']
    need(all(number(v) for v in s.values()) and s['seconds']==6*n and
         2*s['seconds']<=r.DAY and s['jobs_with_submit']<=min(n,s['after_in_12s'])
         and s['after_in_12s']<=s['after'] and s['before']+s['after']<=q['confirmed']
         and s['less']+s['more']+s['neither']<=n and s['both']+s['neither']<=n,'separated bands')
    cost=jc.cost(base)
    need(cost<r.GOAL*r.DAY*r.SCALE,'already above')
    result={};prev=None
    for e in TESTS:
        d=q['bounds'][str(e)];curve=d['curve']
        need(len(curve)==HORIZON and all(number(x) for x in curve)
             and curve==sorted(curve,reverse=True) and curve[0]<=base['job_count']+1 and
             0<=d['reduced']<=min(base['job_count']+1,q['confirmed'])
             and sum(curve)<=d['remaining_s']<=r.DAY and (curve[-1] or sum(curve)==d['remaining_s']),'curve')
        if prev:
            need(all(x<=y for x,y in zip(prev['curve'],curve)) and
                 prev['remaining_s']<=d['remaining_s'] and prev['reduced']>=d['reduced'],'error nesting')
        prev=d
        def rate(ms):
            return (cost+jc.union_ms(curve,1000+ms)*r.GOAL*(r.SCALE//1000))/(r.DAY*r.SCALE)
        z=jc.minimal(curve,base)
        req=max(0,z-1000) if z is not None else None
        if req is not None:
            need(rate(req)>=r.GOAL and (not req or rate(req-1)<r.GOAL),'crossing')
        result[str(e)]=dict(required_ms=req,rates=[rate(x) for x in TRIALS])
    return result
def build(raw):
    log=r.Log(raw)
    days,fixed=jc.inputs();h.verify(fixed,days)
    def one(t):
        end=t+r.DAY
        diag=dict(day=h.numeric(log.interval(t,end)),**h.collect(log.parts,t,end))
        jobs=sorted(j-t for v in log.parts for j in v['jobs'] if t<j<=end)
        paid=supports(log,t,end)
        data=dict(confirmed=len(paid),pair=paired(log,t,end),
            bounds={str(e):cap(jobs,paid,r.DAY,e) for e in TESTS})
        return diag,data
    anchor=days['plan']['fixed']
    base,day=one(anchor)
    others=sorted([one(t) for t in range(anchor,log.left-1,-r.DAY)],key=lambda x:x[0]['day'])
    need(base==fixed['fixed'] and [v[0] for v in others]==fixed['disjoint_unordered'],'fixed / disjoint identities')
    rep=dict(schema=MODE,basis=sha(encode(fixed)),fixed=day,disjoint=[v[1] for v in others],earned=None)
    verify(rep);return rep
def verify(rep):
    days,base=jc.inputs();h.verify(base,days)
    need(rep['schema']==MODE and rep['basis']==sha(encode(base)) and rep['earned'] is None,'no settlement')
    stats=figures(rep['fixed'],base['fixed'])
    other=[figures(q,d) for q,d in zip(rep['disjoint'],base['disjoint_unordered'],strict=True)]
    bounds=rep['fixed']['bounds']['1']
    pooled={k:sum(x['pair'][k] for x in rep['disjoint']) for k in rep['fixed']['pair']}
    return dict(pair=rep['fixed']['pair'],pooled=pooled,curve=bounds['curve'],fixed=stats,
        reduced=bounds['reduced'],remaining_s=bounds['remaining_s'],
        rates_best=[max(s['1']['rates'][i] for s in other) for i in range(len(TRIALS))],
        days=len(other),days_at_12240=sum(s['1']['rates'][0]>=400 for s in other))
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--source',type=Path)
    f=a.parse_args();dest=here/'submission_windows.json'
    if f.source:
        d=build(read(f.source))
        if not dest.exists():save(dest,d,False)
        need(encode(d)==encode(read(dest)),'matching evidence')
    print(json.dumps(verify(read(dest))))
