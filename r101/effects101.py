"""Calibration, conditional sign test and magnitude estimates by input."""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan101 as p
from plan101 import d,TAGS,TIMES,PAIRS,BASE,NEW,need,score87,probe92
def pair_key(b,a):return a+'_'+b
def calibration(series):
    # The positional design is identical to R87. Only the identities of the
    # eight programs change. Work with the actual labels for the contrasts.
    need(len(series)==64,'calibration')
    palette=[r['tag'] for r in series[::8]]
    need(set(palette)==set(TAGS) and [r['tag'] for r in series]==
         [palette[i] for i in score87.labels(score87.ORDER)],'row order')
    out={}
    for t in TIMES:
        fit=score87.effects([v[t] for v in series if v['slot']%8>=2])
        out[t]={pair_key(b,a):score87.compare(fit,palette.index(b),palette.index(a)) for b,a in PAIRS}
    return out
def draw_metric(b,a,fixed,samples,t):
    control=[r[t] for r in fixed if r['tag'] in (a,b)]
    need(len(control)==16 and len(samples)==24,'stratum')
    mark=sum(control)
    counts=Counter(v['tag'] for v in samples)
    need(set(counts)<={a,b},'pair')
    hits=ties=0
    for v in samples:
        signed=(16*v[t]-mark)*(1 if v['tag']==b else -1)
        hits+=signed>0;ties+=signed==0
    return dict(n=[counts[b],counts[a]],ns=[sum(v[t] for v in samples if v['tag']==k) for k in (b,a)],
        threshold_16ns=mark,wins=hits,ties=ties)
def stats(rows):
    need(len(rows)==6 and all(sum(r['n'])==24 for r in rows),'number of trials')
    count=sum(v['wins'] for v in rows)
    ok=probe92.sufficient(count)
    data=dict(raw=rows,hits=count,upper_numerator=str(probe92.tail(144,count)),direction_ok=ok,
              paired_inputs=[],speed_ratio=None,matched_TOPS=None,gate=False)
    if any(not min(r['n']) for r in rows):return data
    def means(i):return [F(v['ns'][i],v['n'][i]) for v in rows]
    base=means(0);arm=means(1)
    good=[i+3 for i in range(6) if base[i]-arm[i]>=650000]
    speed=sum(base)/sum(arm)
    tops=[F(6*d.OPS,1000)/sum(xs) for xs in [base,arm]]
    # No probe deletions. The per-input means have equal weight even if
    # the coin gave unequal numbers of launches.
    data.update(paired_inputs=good,speed_ratio=float(speed),matched_TOPS=list(map(float,tops)),
        gate=ok and speed>F('1.02244') and tops[1]>F('2311.7824') and len(good)>=5)
    return data
def analyze(trials,sound):
    need(len(trials)==2112 and type(sound) is bool,'length')
    cal=[];pairs={pair_key(*pair):{t:[] for t in TIMES} for pair in PAIRS};plain=[]
    for i in range(6):
        start=352*i
        fixed=trials[start:start+64];samples=trials[start+64:start+352]
        need([r['tag'] for r in fixed]==p.balanced(i) and all(r['phase']=='plain' and r['slot']==j and r['index']==i+3
             for j,r in enumerate(fixed)),'balanced')
        bins=[[] for _ in PAIRS]
        for j,r in p.probes(i):
            v=samples[j]
            need(v['phase']=='draw' and v['slot']==j and v['index']==i+3 and v['tag'] in PAIRS[r],'position')
            bins[r].append(v)
        plain.extend(fixed);cal.append(calibration(fixed))
        for (b,a),rows in zip(PAIRS,bins,strict=True):
            for t in TIMES:pairs[pair_key(b,a)][t].append(draw_metric(b,a,fixed,rows,t))
    tests={key:{t:stats(raw) for t,raw in items.items()} for key,items in pairs.items()}
    exact={}
    for t in TIMES:
        small={}
        for k in TAGS:
            v=[r[t] for r in plain if r['tag']==k]
            need(len(v)==48,'control times')
            small[k]=dict(n=48,ns=sum(v),tops=48*d.OPS/(1000*sum(v)))
        exact[t]=small
    evidence={};candidates=[]
    for k in NEW:
        common=set(range(3,9));raw=True;draw=True
        for b in BASE:
            key=pair_key(b,k)
            for t in TIMES:
                variant=exact[t][k]['ns'];nominal=exact[t][b]['ns']
                raw&=F(nominal,variant)>F('1.02244') and F(48*d.OPS,1000*variant)>F('2311.7824')
                valid={i+3 for i,z in enumerate(cal) if score87.qualifies(z[t][key])}
                trial=tests[key][t]
                draw&=trial['gate']
                common&=valid&set(trial['paired_inputs'])
        ok=sound and raw and draw and len(common)>=5
        evidence[k]=dict(common=sorted(common),fixed=raw,random=draw,advance=ok)
        if ok:candidates.append(k)
    return dict(calibration=cal,plain=exact,comparisons=tests,candidates=candidates,evidence=evidence)
