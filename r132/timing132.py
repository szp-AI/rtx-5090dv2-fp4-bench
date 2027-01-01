"""Balanced short comparisons. Keep a matched control, six inputs and all timing definitions separate."""
from itertools import combinations
from collections import Counter
OPS=70093866270720
WORDS=4177920
TARGET=3352
NS_PER_TOP=1000
CLOCKS=('wall_ns','inside_ns','event_ns')
def need(q,s):
    if not q:raise ValueError(s)
def total(rows):
    return [sum(row[t] for row in rows) for t in CLOCKS]
def entries(rows):
    need(len(rows)==48 and Counter(row['index'] for row in rows)==dict.fromkeys(range(3,9),8),'balanced input counts')
    for row in rows:
        need(row['phase']=='plain' and row['words']==WORDS and row['errors']==0 and row['boundaries'] is True,'checked job')
        a,b,s,c,d=[row[k] for k in ('include_start','begin_ns','submit_ns','end_ns','checked_ns')]
        need(0<=a<=b<=s<c<=d and c-b==row['wall_ns'] and c-s==row['inside_ns'] and row['event_ns']>0,'clock edges')
    return [total([r for r in rows if r['index']==j]) for j in range(3,9)]
def sensitivity(x,control):
    # Omit exactly the same inputs on both sides. Every input still present has eight observations.
    result=[]
    for skipped in (0,1,2):
        contrasts=[]
        for keep in combinations(range(6),6-skipped):
            def worst(sets):
                return max(sum(sets[j][clock] for j in keep) for clock in range(3))
            denominator=worst(x)
            ref=worst(control)
            contrasts.append((ref,denominator,[j+3 for j in keep]))
        def better(a,b):return a[0]*b[1]>b[0]*a[1]
        low=high=contrasts[0]
        for v in contrasts[1:]:
            if better(v,high):high=v
            if better(low,v):low=v
        result.append(dict(omitted=skipped,tested=len(contrasts),low=list(low),high=list(high)))
    return result
def stats(rows,cases,control):
    n=len(rows)
    sums=total(rows)
    conservative=max(sums)
    before=sum(r['begin_ns']-r['include_start'] for r in rows)
    after=sum(r['checked_ns']-r['end_ns'] for r in rows)
    whole=sum(r['checked_ns']-r['include_start'] for r in rows)
    need(whole==before+sums[0]+after,'duration split')
    budget=OPS*n//(TARGET*NS_PER_TOP)
    return dict(jobs=n,words=WORDS*n,logical_operations=OPS*n,clocks_ns=sums,
                per_input_ns=cases,largest_total_ns=conservative,setup_ns=before,tail_ns=after,
                observed_ns=whole,budget_ns=budget,excess_ns=conservative-budget,
                compared_with_q0=sensitivity(cases,control))
def panel(rows,tags):
    need(len(rows)==384 and len(tags)==len(set(tags))==8 and 'q0' in tags and 'xv32O3' in tags,'panel')
    buckets={t:[r for r in rows if r['tag']==t] for t in tags}
    cases={t:entries(v) for t,v in buckets.items()}
    return {t:stats(v,cases[t],cases['q0']) for t,v in buckets.items()}
def balanced(k,rows):
    tags={106:[['q0','xv32O3','c1','c16','c24','c31','c32','c64'],
               ['q0','xv32O3','d1','d32','c1','c24','c31','c32']],
          'trial':[['q0','xv32O3','s04','s08','s16','s32','alt8','grp8']],
          113:[['q0','xv32O3','c1','c31','tap0','tap1','tap3','tap6']]}[k]
    plain=[r for r in rows if r['phase']=='plain']
    need(len(plain)==384*len(tags),'plain measurements')
    out=[[] for _ in tags]
    for j,row in enumerate(plain):
        i,s=divmod(j,len(tags)*64)
        need((row['index'],row['slot'])==(i+3,s),'input and slot')
        p=(i+s//64)%len(tags)
        out[p].append(row)
    return [panel(v,t) for v,t in zip(out,tags,strict=True)]
def evaluate(k,doc,report):
    p=report['policy']
    rows=doc['rows']
    stage=dict(stage=k,observed_end_ns=doc['end_ns'],rows=len(rows),word_count=len(rows)*WORDS,
               inputs_returned=report['transfers']['inputs_after'],polls=report['board']['polls'],duration_pass=None)
    need(report['transfers']['results']==len(rows),'output count')
    if k in (106,'trial',113):
        z=balanced(k,rows)
        candidates=p['results']['candidates']
        need((p['timing_usable'] is True or not candidates) and all(any(t in v for v in z) for t in candidates),'qualified labels')
        stage.update(usable=p['timing_usable'],candidates=candidates,panels=z,ranges=p['exact_tensor_ranges'],
                     event_excess=p['event_excess'],gap_ns=p['internal_gap_ns'])
    return stage
