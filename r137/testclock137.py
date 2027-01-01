"""Compatibility with R134. The altered clocks here are solely in test134 synthetic examples."""
from pathlib import Path
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import clock137 as clock,ms137 as ms,test134 as t
from base137 import need,sha,enc,verified
def controls():
    cases=list(range(30500000,30540741))
    # Integer neighbors of exponent transitions and half-integer ties throughout the allowed range.
    for e in range(-20,11):
        y=round(1000000*2.**e)
        cases.extend(range(max(1,y-159),min(1200000000,y+160)))
    for x in [7812,23437,39062,54687]:
        cases.extend(range(x-3,x+4))
    cases.extend(1+(179*7919*i+8811)%(1200000000-1) for i in range(70000))
    need(all(ms.possible(v)==(ms.from_float(v)==v) for v in cases),'integer inverse')
    need(sum(not ms.possible(v) for v in cases[:40741])==19381,'size')
    need(not any(ms.possible(v) for v in (False,0,-1,'42',None,1.2,1200000000)),'invalid')
    need(ms.possible(30500000) and not ms.possible(30500001),'example')
    return len(cases)
def artificial():
    on,off=t.build()
    projected=deepcopy(t.example(on,off,None)['records'])
    nc=0
    for v in projected:
        stage=v['stage']
        if stage not in t.p.ACTIVE:continue
        prior=t.ev.reduce_full(v)[0]
        rows,_=t.p.recover(stage,prior)
        for r in v['vectors']:
            a=r[4]
            r[4]=ms.from_float(a)
            nc+=int(r[4]!=a)
        for r in rows:r['event_ns']=ms.from_float(r['event_ns'])
        if stage=='trial':
            z=t.p.effects101.analyze(rows,v['usable'])
        else:
            fixed=[r for r in rows if r['phase']=='plain']
            held=[r for r in rows if r['phase']=='draw']
            policy=t.p.effects106 if stage==106 else t.p.assess113
            z=policy.analyze(fixed,held,v['usable'])
        v['scoring']=sha(enc(z))
    need(nc==1722,'earlier synthetic examples')
    data=t.ev.pack(projected)
    cover=[[106,1854],['trial',2232],[113,1080]]
    need(clock.audit(data)==dict(all_checked=cover,selected_stage=None,continuous_result=None),'full example')
    return data
def changed(data):
    x=deepcopy(data['records'])
    # This is a warm-up event. Changing it does not affect any panel score or create excess.
    a=x[2]['vectors'][10]
    need(a[4]!=30500001 and not t.ev.violation(a[2],30500001),'counterexample')
    a[4]=30500001
    raw=t.ev.pack(x)
    need(enc(t.ev.read(data)[0])==enc(t.ev.read(raw)[0]),'old scoring unchanged')
    t.reject(clock.audit,raw,why='impossible binary32 millisecond event')
    # The equal and opposite counterexample remains feasible as a pair of binary32 observations.
    x=deepcopy(data['records'])
    r=x[2]['vectors']
    a,b=r[30],r[79]
    need(a[4]==b[4]==30500111,'same input')
    a[4]+=100006
    b[4]-=100006
    need(a[4]+b[4]==61000222 and ms.verify([a[4],b[4]])==2,'feasible pair')
    t.reject(clock.audit,t.ev.pack(x),why='recomputed event excess')
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--pipe']),'mode')
    n=controls()
    data=artificial()
    changed(data)
    if sys.argv[1:]:print(enc(data).decode())
    else:print('Synthetic only',n,'integer tests, 5166 screen events, two different rejection reasons')
