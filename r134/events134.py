"""Recount every wall/event discrepancy, before any panel reduction or score comparison."""
from pathlib import Path
import sys,struct
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base134 import need,enc,p,prior,sha,sources,a,b
PHASES=('layout','warm','plain','draw','profiled')
EXTRA=('draw_intervals','submit_durations','nomination')
def event_value(n):
    """Round positive FP32 milliseconds to nearest integer ns, ties to even."""
    need(type(n)is int and 0<n<1200000000,'event range')
    ms=struct.unpack('<f',struct.pack('<f',n/1000000))[0]
    return round(ms*1000000)
def representable(n):
    return p.integer(n,1,1199999999) and event_value(n)==n
def violation(wall,event):
    return 999*event-2000000>1000*wall
def phases(k):
    n,d,g=p.ACTIVE[k]
    arms=10 if k==106 else 8
    order=['layout']*arms+['warm']*(2*arms)
    if k=='trial':order+=(['plain']*64+['draw']*288)*6
    else:order+=['plain']*n+['draw']*d
    order+=['profiled']*g
    need(len(order)==p.STAGES[k][0] and order.count('plain')==n and order.count('draw')==d,'phase schedule')
    return order
def common(v):
    k=v['stage']
    need(type(k) in (int,str) and k in p.STAGES,'stage type')
    need(p.integer(v['observed_end_ns'],11900000001,119999999999) and
         p.integer(v['polls'],15,999999),'local acquisition span and polls')
    return k
def valid(vectors,k,labels,stop,sub=None):
    need(type(vectors) is list and len(vectors)==len(labels),'vector shape')
    over={phase:0 for phase in PHASES}
    previous=11900000000
    edges=[]
    for i,(vec,phase) in enumerate(zip(vectors,labels,strict=True)):
        r=p.back(vec)
        need(representable(r['event_ns']),'event cannot come from FP32 milliseconds')
        start,end=r['include_start'],r['checked_ns']
        need(previous<start<111000000000 and end<stop and (k=='trial' or end<116000000000),'original endpoints')
        if sub is not None:need(p.integer(sub[i],1,r['inside_ns']),'launch interval')
        previous=end
        over[phase]+=int(violation(r['wall_ns'],r['event_ns']))
        edges.append((start,end))
    return over,edges
def span(x,lo,hi):
    need(type(x) is list and len(x)==2 and all(type(a) is int for a in x) and lo<x[0]<=x[1]<hi,'late assignment span')
def reduce_full(v):
    k=common(v)
    if k not in p.ACTIVE:return v,None
    labels=phases(k)
    times=v['draw_intervals'];chosen=v['nomination'];sub=v['submit_durations']
    n,d,g=p.ACTIVE[k]
    need(type(times) is list and len(times)==d,'late assignments')
    if k=='trial':need(chosen is None and sub is None,'no extra clocks in R101')
    else:need(type(sub) is list and len(sub)==len(labels),'submission count')
    over,edges=valid(v['vectors'],k,labels,v['observed_end_ns'],sub)
    total=sum(over.values())
    need(p.integer(v['event_excess'],0,len(labels)) and total==v['event_excess'] and
         (not v['usable'] or total==0),'recomputed event excess')
    previous=0
    draw=0
    plain=[];score=[]
    for phase,vec,(start,end) in zip(labels,v['vectors'],edges,strict=True):
        if phase in ('plain','draw'):score.append(vec)
        if phase=='plain':plain.append(vec)
        if phase=='draw':
            span(times[draw],previous,start)
            if draw==0 and k!='trial':span(chosen,previous,times[draw][0])
            draw+=1
        previous=end
    need(len(plain)==n and draw==d and labels.count('profiled')==g,'score coverage')
    old={t:x for t,x in v.items() if t not in EXTRA}
    old['vectors']=score
    return old,dict(stage=k,checked=len(edges),draws=draw,by_phase=over,total=total)
def expand(old,d):
    k=common(old)
    if k not in p.ACTIVE:return old
    need([r['phase'] for r in d['rows']]==phases(k),'source order')
    choice=d.get('nominated')
    out=dict(old,vectors=[p.elapsed(r) for r in d['rows']],
             submit_durations=None if k=='trial' else [r['submitted_ns']-r['submit_ns'] for r in d['rows']],
             draw_intervals=[[row[0],row[2]] for row in d['draws']],
             nomination=None if choice is None else [choice[0],choice[2]])
    need(enc(reduce_full(out)[0])==enc(old) and [x[1] for x in d['draws']]==old['bits'],'original comparison')
    return out
def pack(entries):
    return dict(schema=134,kind='complete screen clocks',programs=sources(),records=entries,timing_digest=sha(enc(entries)))
def read(data):
    need(type(data) is dict and type(data.get('records')) is list and enc(data)==enc(pack(data['records'])),'canonical R134')
    reduced=[];checked=[]
    for v in data['records']:
        r,z=reduce_full(v)
        reduced.append(r)
        if z is not None:checked.append(z)
    prev=prior.pack(reduced)
    report=prior.read(prev)
    report['clock_checks']=checked
    return report,prev
def legacy(data):
    need(type(data) is dict and type(data.get('records')) is list,'R132')
    checks=[]
    for v in data['records']:
        k=common(v)
        if k not in p.ACTIVE:continue
        labels=[t for t in phases(k) if t in ('plain','draw')]
        over,_=valid(v['vectors'],k,labels,v['observed_end_ns'])
        m=sum(over.values());missing=p.STAGES[k][0]-len(labels)
        need(p.integer(v['event_excess'],m,m+missing) and (not v['usable'] or not m),'visible event excess')
        checks.append(dict(stage=k,visible=len(labels),omitted=missing,visible_excess=m))
    prior.read(data)
    return dict(inspected='R132 visible only',complete=False,checks=checks,continuous_result=None)
