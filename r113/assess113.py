"""Test the sole nominee separately against each of the four concurrent controls."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan113 as p,effects106 as e
from plan113 import need,TIMES,TAGS,BASE
def analyze(plain,probes,sound):
    need(len(plain)==384 and len(probes)==576 and type(sound) is bool,'stages')
    name=p.select(plain)
    matches=p.pairs(name)
    groups=[]
    for i in range(6):
        bins=[[] for _ in matches]
        for j,b in p.probes(i):
            x=probes[96*i+j]
            need(x['phase']=='draw' and x['index']==i+3 and x['slot']==j and x['tag'] in matches[b],'assignment')
            bins[b].append(x)
        groups.append(bins)
    blocks=[plain[64*i:64*i+64] for i in range(6)]
    sums=e.describe(plain,TAGS)
    cal=[e.calibration(v,matches) for v in blocks]
    reviews={}
    for k,(base,arm) in enumerate(matches):
        part={}
        for time in TIMES:
            strata=[e.legacy.draw_metric(base,arm,block,groups[i][k],time) for i,block in enumerate(blocks)]
            part[time]=e.legacy.stats(strata)
        reviews[e.key(base,arm)]=part
    gate=e.gate(name,BASE,sums,cal,reviews)
    inside={tag:sum(v['checked_ns']-v['include_start'] for v in plain if v['tag']==tag) for tag in TAGS}
    qualified=sound and gate['pass_gate']
    return dict(selected=name,plain=sums,calibration=cal,comparisons=reviews,primary=gate,
        checked_48_ns=inside,advance=qualified,candidates=[name] if qualified else [])
