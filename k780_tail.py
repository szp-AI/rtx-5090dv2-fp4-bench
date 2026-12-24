"""CPU-only CTA tail analysis on public k780_scale.json. Python >= 3.10."""
from pathlib import Path
from itertools import combinations
from statistics import median,quantiles,correlation
from collections import Counter
import json

def need(t):
    if not t: raise ValueError("missing or inconsistent block timings")

def width(x):
    p=quantiles(x,n=10,method='inclusive')
    return p[-1]-p[0]

def analyze(rows):
    entries=[]
    sm_cycles=[]
    for row in rows:
        raw=row['timing']
        start,end,ticks,sid,last=zip(*raw)
        n=row['blocks']
        need(n==len(raw)==len(set(sid))==170 and sid==last)
        need(min(end)>max(start) and min(ticks)>0 and row['limit']==400)
        if sm_cycles: need(set(sm_cycles[-1])==set(sid))
        sm_cycles.append(dict(zip(sid,ticks)))
        span=max(end)-min(start)
        durations=[e-s for s,e in zip(start,end)]
        # An intentionally optimistic counterfactual, all CTAs run the fastest
        # observed duration in this launch, start together and have zero overhead.
        ops=row['ops_block']*n
        need(abs(ops/(1e9*row['ms'])-row['event_T'])<0.0001)
        entries.append(dict(start_us=width(start)/1e3,end_us=width(end)/1e3,
                  ticks_pct=width(ticks)*100/median(ticks),
                  span_T=ops/(span*1000), event_T=ops/(1e9*row['ms']),
                  all_median_T=ops/(median(durations)*1000),
                  all_fast_T=ops/(min(durations)*1000),
                  tail_pct=100*(span/median(durations)-1)))
    need(len(sm_cycles)==11)
    # Remove each launch's common level. Compare physical SM IDs between runs.
    ids=sorted(sm_cycles[0])
    rel=[[r[i]/median(r.values()) for i in ids] for r in sm_cycles]
    corrs=[correlation(a,b) for a,b in combinations(rel,2)]
    top=[set(sorted(ids,key=d.get)[-34:]) for d in sm_cycles]
    counts=Counter(i for t in top for i in t)
    summary={k:median(r[k] for r in entries) for k in entries[0]}
    summary.update(same_sm_r=median(corrs),max_slow=max(counts.values()),
        min_slow=min(counts[i] for i in ids),maximum_fast_T=max(r['all_fast_T'] for r in entries))
    return summary

if __name__=='__main__':
    data=json.loads(Path(__file__).with_name('k780_scale.json').read_text('utf8'))
    for mode in ('u8mix','fp4sp','ffma'):
        for size in (256,512):
            rows=[r for r in data['rows'] if (r['mode'],r['nt'],r['blocks'])==(mode,size,170)]
            print(mode,size,' '.join('%s=%.5f'%(k,v) for k,v in analyze(rows).items()))
