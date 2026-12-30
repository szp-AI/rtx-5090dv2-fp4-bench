"""Estimate the best per-family nomination and verify held-out assignments after selection."""
from pathlib import Path
import sys
from fractions import Fraction as F
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan106 as p
from plan106 import d,BASE,TIMES,need,score87,effects101 as legacy
def key(b,k):return k+'_'+b
def describe(series,options):
    out={}
    for t in TIMES:
        items={}
        for a in options:
            xs=[v[t] for v in series if v['tag']==a]
            need(len(xs)==48,'calibration count')
            items[a]=dict(n=48,ns=sum(xs),tops=48*d.OPS/(1000*sum(xs)))
        out[t]=items
    return out
def calibration(block,comparisons):
    need(len(block)==64,'size')
    ring=[v['tag'] for v in block[::8]]
    need([v['tag'] for v in block]==[ring[k] for k in score87.labels(score87.ORDER)],'square')
    answer={}
    for t in TIMES:
        fit=score87.effects([v[t] for v in block if v['slot']%8>=2])
        answer[t]={key(b,k):score87.compare(fit,ring.index(b),ring.index(k)) for b,k in comparisons}
    return answer
def gate(target,rivals,plain,cal,tests):
    raw=held=True
    common=set(range(3,9))
    for b in rivals:
        label=key(b,target)
        for t in TIMES:
            u=plain[t][target]['ns'];v=plain[t][b]['ns']
            raw&=F(v,u)>F('1.02244') and F(48*d.OPS,1000*u)>F('2311.7824')
            contrast=tests[label][t]
            held&=contrast['gate']
            common&=set(contrast['paired_inputs'])
            common&={i+3 for i,v in enumerate(cal) if score87.qualifies(v[t][label])}
    return dict(fixed=raw,random=held,inputs=sorted(common),pass_gate=raw and held and len(common)>=5)
def analyze(plain,probes,sound):
    need(len(plain)==768 and len(probes)==864 and type(sound) is bool,'stages')
    selected=p.select(plain)
    matches=p.pairs(selected)
    groups=[[] for _ in range(6)]
    for i in range(6):
        bins=[[] for _ in matches]
        for j,b in p.probes(i):
            x=probes[144*i+j]
            need(x['phase']=='draw' and x['index']==i+3 and x['slot']==j and x['tag'] in matches[b],'assignment')
            bins[b].append(x)
        groups[i]=bins
    out=[];passed=[]
    for panel,target in enumerate(selected):
        subset=matches[3*panel:3*panel+3]
        blocks=[p.extract(plain,i,panel) for i in range(6)]
        sums=describe([r for block in blocks for r in block],p.PANELS[panel])
        cal=[calibration(v,subset) for v in blocks]
        checks={}
        for k,(b,t) in enumerate(subset):
            check={}
            for time in TIMES:
                segments=[legacy.draw_metric(b,t,block,groups[i][panel*3+k],time) for i,block in enumerate(blocks)]
                check[time]=legacy.stats(segments)
            checks[key(b,t)]=check
        decision=gate(target,BASE,sums,cal,checks)
        rival=subset[2][0]
        extra=gate(target,BASE+[rival],sums,cal,checks)
        advance=decision['pass_gate'] and sound
        if advance:passed.append(target)
        # A claim about splitting needs the same-image one-shot comparison too.
        split=sound and extra['pass_gate'] and len(p.ARGS[target])>1
        out.append(dict(selected=target,plain=sums,calibration=cal,comparisons=checks,
            primary=decision,secondary=extra,within_family=rival,advance=advance,split_advantage=split))
    return dict(selected=selected,panels=out,candidates=passed)