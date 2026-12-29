"""Paired FP4 timing. Match position, input and two preceding physical batches.
No hardware access. A short experiment cannot certify sustained throughput.
"""
from pathlib import Path
from fractions import Fraction
from collections import defaultdict
import sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import matched,balanced_history as design
from stream_protocol import OPS,NS,need,number,encode
BASE='q0'
AUX='q0_repeat'
INDEX=(1,2,4,7,3,8,6,5)
CLOCKS=('wall_ns','event_ns','checked_span_ns')
def plan(challenger):
    need(type(challenger) is str and challenger!=BASE,'comparison')
    rows=[]
    for mirror in (0,1):
        for side in ([1,0] if mirror else [0,1]):
            for q in design.section(8,side,mirror):
                pos=q['position']
                rows.append(dict(**q,side=side,mirror=mirror,index=INDEX[(pos+side*3)%8],
                                 arm=(BASE,challenger)[q['bit']],ordinal=len(rows)))
    return rows
def cells(rows):
    step=design.length(8)
    need(len(rows)==4*step,'comparison size')
    for j in range(2):
        design.require_mirrors(rows[j*step:(j+1)*step],rows[(3-j)*step:(4-j)*step],8)
    groups=defaultdict(lambda:[[],[]])
    for i,r in enumerate(rows):
        j=r['position']
        if j<0:continue
        recent=rows[i-design.DEPTH:i]
        need([q['position'] for q in recent]==list(range(j-design.DEPTH,j)) and
             ''.join(str(q['bit']) for q in recent)==r['history'],'physical prefix')
        key=(r['side'],j,r['index'],r['history'],tuple(t['index'] for t in recent))
        groups[key][r['bit']].append(r)
    need(len(rows)==3688 and len(groups)==512,'coverage')
    for a,b in groups.values():
        need([x['mirror'] for x in a]==[0,1]==[x['mirror'] for x in b],'two visits')
        need(sum(x['ordinal'] for x in a)==sum(x['ordinal'] for x in b),'linear drift balance')
    return groups
def verify(challenger,records):
    rows=plan(challenger)
    need(len(rows)==len(records),'complete series')
    keys=set(rows[0])
    for p,q in zip(rows,records):
        need(encode(p)==encode({k:q[k] for k in keys}) and q['count']==4 and number(q['count']),'row identity')
        need(all(number(q[k]) and 0<q[k]<2*NS for k in CLOCKS),'clock')
        need(q['checked_span_ns']>=q['wall_ns'],'readback span')
    sets=cells(records)
    scored=[x for x in records if x['position']>=0]
    def pair(xs,k):
        ns=[sum(x[k] for x in xs if x['bit']==b) for b in (0,1)]
        n=len(xs)//2
        need(sum(x['bit'] for x in xs)==n>0 and len(xs)==2*n,'arm count')
        q=[Fraction(n*4*OPS,t*1000) for t in ns]
        return dict(base=float(q[0]),probe=float(q[1]),gain_pct=float(100*(q[1]/q[0]-1)),per_arm=4*n)
    out={}
    for k in CLOCKS:
        def group(key,values,drop=False):
            return [pair([x for x in scored if (x[key]==i)!=drop],k) for i in values]
        out[k]=dict(joint=pair(scored,k),direction=group('side',range(2)),half=group('mirror',range(2)),
                    input=group('index',range(1,9)),previous=group('history',design.CONTEXTS),
                    worst_delete_one_input_pct=min(z['gain_pct'] for z in group('index',range(1,9),True)),
                    faster_cells=sum(sum(x[k] for x in a)>sum(x[k] for x in b) for a,b in sets.values()))
    return dict(arm=challenger,control=BASE,matched_cells=len(sets),prefix_launches=6560,
                scored_launches=8192,clocks=out,sustained_pass=None)
def screen_signal(candidate,control):
    need(control['arm']==AUX and candidate['arm'] not in [BASE,AUX],'placebo comparison')
    # One independent check. No short score can replace the 1800 s record.
    by_clock={}
    for key in CLOCKS[:2]:
        real=candidate['clocks'][key]
        null=control['clocks'][key]
        error=max(abs(y['gain_pct']) for s in ('direction','half') for y in null[s])
        margin=max(2.244,error)
        lower=min(y['gain_pct'] for s in ('direction','half') for y in real[s])
        prior=[x['gain_pct'] for x in real['previous']]
        by_clock[key]=dict(noise_pct=error,minimum_pct=lower,criterion_pct=margin,
              min_history_pct=min(prior),nonpositive_histories=sum(x<=0 for x in prior),
              repeatable=lower>margin and min(prior)>0 and real['worst_delete_one_input_pct']>0 and
                         sum(y['gain_pct']>0 for y in real['input'])>=6)
    return dict(checks=by_clock,repeatable=all(x['repeatable'] for x in by_clock.values()),
                goal_reached=None)

def simulated(rows,gain=0,drift=False):
    for j,x in enumerate(rows):
        q=x['side']+x['index']+x['position']-1
        ns=124_000_000+6_000_000*int(q%2==0)-x['bit']*gain
        if drift:ns+=j*(200+17*x['index']+int(x['history'] or '00',2)*130+x['position']*9)
        yield dict(**x,count=4,wall_ns=ns,event_ns=ns-15000,checked_span_ns=ns+4_000_000)
def demo():
    orig=list(matched.schedule(BASE,'probe',list(range(1,9))))
    a=matched.contrast(list(simulated(orig)),BASE,'probe',list(range(1,9)))
    b=verify('probe',list(simulated(plan('probe'))))
    c=verify('probe',list(simulated(plan('probe'),drift=True)))
    return dict(simulation_only=True,
                old_gain=a['clocks']['wall_ns']['pooled']['percent'],old_nomination=a['eligible_for_duration'],
                matched_gain=b['clocks']['wall_ns']['joint']['gain_pct'],
                matched_gain_with_drift=c['clocks']['wall_ns']['joint']['gain_pct'])
if __name__=='__main__':print(demo())
