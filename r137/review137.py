"""Offline replay of the graph experiment, including setup, ranges, samples and every time pair."""
from pathlib import Path
import sys,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan137 as p,judge137 as judge,ms137
from base137 import classic as c,need,sha,enc,key,old,clients,paired78,a,b,graph,large,verified,sources
from collections import Counter
HEX=re.compile('[0-9a-f]{64}')
def number(v):return type(v) is int and 0<v<2**53
def validhash(s):return type(s) is str and HEX.fullmatch(s)
def setup(doc,plan):
    q=doc['setup']
    need(set(q)=={'start','build','upload','sync','end','nodes','edges'},'setup shape')
    begin,u,s,end=[q[k] for k in ('start','upload','sync','end')]
    need(all(number(t) for t in (begin,u,s,end)) and
         doc['samples'][11]['sample_ns']<begin<u<s<=end<doc['samples'][12]['start_ns'],'setup bracket')
    last=begin;items=0
    labels=[(i,t) for i in range(9) for t in graph.GRAPHS]
    need(type(q['build']) is list and len(q['build'])==plan['setup_cases'],'graph count')
    for rec,(i,t) in zip(q['build'],labels,strict=True):
        h,tag,n,origin,added,checked,created=rec
        need(type(rec) is list and all(number(x) for x in (n,origin,added,checked,created)) and
            type(h) is int and (i,t)==(h,tag) and n==len(graph.sequence(i,t)),'graph build')
        need(last<=origin<=added<=checked<=created<=u,'creation times')
        items+=n
        last=created
    need(type(q['nodes']) is type(q['edges']) is int and items==q['nodes']==plan['nodes'] and
         items-54==q['edges']==plan['edges'],'node counts')
    return dict(total_ns=end-begin,creation_ns=u-begin,upload_ns=end-u,submission_ns=s-u,waiting_ns=end-s)
def ordered(doc):
    rows=doc['rows'];draws=doc['draws']
    need(type(rows) is type(draws) is list and len(rows)==p.END and len(draws)==864,'row count')
    flags=[]
    for i,item in enumerate(draws,p.DRAW):
        need(type(item) is list and len(item)==3 and all(type(n) is int for n in item),'assignment shape')
        lo,z,hi=item
        need(z in (0,1) and rows[i-1]['checked_ns']<lo<=hi<rows[i]['include_start'],'draw timing')
        flags.append(z)
    start,labels,end=doc['nominated']
    need(number(start) and number(end) and rows[p.DRAW-1]['checked_ns']<start<=end<draws[0][0] and
         labels==p.select(rows[p.FIRST:p.DRAW]),'nomination')
    return p.order(labels,flags)
def clocks(doc,q):
    last=0;over=Counter();issued=0;launched=0
    allowed=set('phase index slot tag include_start begin_ns submit_ns submitted_ns end_ns checked_ns event_ns wall_ns inside_ns launches submissions graph_index words errors boundaries grid nt'.split())
    for r,want in zip(doc['rows'],ordered(doc),strict=True):
        need(set(r)==allowed and all(type(n) is int and 0<=n<2**53 for t,n in r.items() if t not in ('phase','tag','boundaries')),'fields')
        phase,i,j,t=want
        need(tuple(r[k] for k in ('phase','index','slot','tag'))==want,'command order')
        values=q['arms'][key(t)]
        steps=graph.sequence(i,t)
        index=1+i*6+graph.GRAPHS.index(t) if t in graph.GRAPHS else 0
        count=1 if index else len(steps)
        need(r['launches']==len(steps) and r['submissions']==count and r['graph_index']==index,'matched submission')
        need(r['grid']==values['grid'] and r['nt']==values['nt'] and r['words']==p.WORDS and
             r['boundaries'] is True and r['errors']==0,'geometry and output')
        a0,x,y,z,h,e=[r[n] for n in ('include_start','begin_ns','submit_ns','submitted_ns','end_ns','checked_ns')]
        need(last<a0<x<=y<z<=h<e<116000000000 and a0<111000000000 and
             h-x==r['wall_ns']<1400000000 and r['inside_ns']==h-y and 0<r['event_ns']<1200000000,'timing')
        need(ms137.possible(r['event_ns']),'binary32 milliseconds')
        if verified.ev.violation(h-x,r['event_ns']):over[phase]+=1
        last=e
        issued+=count;launched+=len(steps)
    return dict(over=dict(over),excess=sum(over.values()),submissions=issued,nodes=launched)
def profile(doc,q):
    count={t:[] for t in p.TAGS}
    need(type(doc['groups']) is list and len(doc['groups'])==12,'profile groups')
    for j,(g,s) in enumerate(zip(q['order'],doc['groups'],strict=True)):
        first=p.PROFILE+j*16
        rows=doc['rows'][first:first+16]
        data=old.counters(g,s,rows)
        for v,cs in zip(rows,data,strict=True):
            need(all(number(x) or type(x) is float and 0<x<2**53 and x.is_integer() for x in cs) and
                 cs[2]==q['instructions'],'integer counts')
            count[v['tag']].append(dict(v,**dict(zip('EATRW',cs,strict=True))))
    for t,rows in count.items():need(len(rows)==(24 if t in p.BASE else 12),'per-tag profile range')
    return {k:old.sum_counts('EATRW',rows) for k,rows in count.items()}
def transfers():
    return dict(loaded=18,returned=18,seeded=p.END,kept=0,starts=0,results=p.END,inputs_after=18,c_after=0)
def audit(doc,expected=None):
    allowed=set('complete code plan previous proof_capacity setup device_capacity host_sizes device_sizes availability_bytes rows groups nominated draws transfers verified_inputs board samples checkpoints client_checks paired_queries end_ns seen rechecks final_check after_release'.split())
    need(type(doc) is dict and set(doc)==allowed and doc['complete'] is True,'complete record')
    q=p.verify()
    need(doc['code']==sources() and doc['plan']==sha(enc(q)),'published programs')
    prior=doc['previous']
    need(set(prior)=={'stages','review','capacity'} and validhash(prior['review']) and
         type(prior['stages']) is list and len(prior['stages'])==7 and
         all(type(v) is list and len(v)==2 and all(validhash(z) for z in v) for v in prior['stages']),'previous references')
    need(expected is None or enc(prior)==enc(expected),'local evidence')
    need(enc(doc['device_capacity'])==enc(doc['proof_capacity'])==enc(prior['capacity']),'same capacities')
    capacity=c.val.capacity(q,doc['device_capacity'])
    need(doc['verified_inputs']==18 and type(doc['verified_inputs']) is int and
         enc(doc['transfers'])==enc(transfers()),'return checks')
    for k in ('host_sizes','device_sizes'):
        need(set(doc[k])=={'EATRW'} and number(doc[k]['EATRW']),'counter availability')
    need(number(doc['availability_bytes']) and doc['availability_bytes']<2**24,'size')
    build=setup(doc,q)
    times=clocks(doc,q)
    metrics=profile(doc,q)
    rows=doc['rows']
    sys.path.insert(0,str(c.d.base/'r61'))
    import review
    stats=review.meter(doc,rows,first=p.FIRST,required=('plain','draw','profiled'))
    clients.sequence(doc)
    observations=paired78.verify(doc)
    identity=b.paired.audit(doc['board'],doc)
    need(all(x['W']>0 for x in doc['samples']) and all(y['W']>0 for r in doc['rechecks'] for y in r[3:]),'power')
    c.d.pin(c.d.base/'r64/power_interval.py','194d398170336292bae73f7e7b29e56d32fc6be0e77d3cc31d678f1f00f6c7e5')
    sys.path.insert(0,str(c.d.base/'r64'))
    import power_interval
    energy=power_interval.compare(doc['samples'],rows[p.FIRST]['include_start'],rows[-1]['checked_ns'])
    active=doc['samples'][12:-1]
    gap=max(y['e1_ns']-x['e0_ns'] for x,y in zip(active,active[1:]))
    usable=not times['excess'] and gap<=10**9 and energy['consistent'] is True and energy['enough_coverage'] is True
    result=judge.analyze(rows,usable,build['total_ns'])
    return dict(timing_usable=usable,results=result,setup=build,by_clock=times,capacity=capacity,
        counters=metrics,range_count=192,hardware_tensor=192*q['instructions'],coverage=stats,
        electrical=energy,gap_ns=gap,board=identity,dual=observations,words=len(rows)*p.WORDS,
        duration_result=None,independent_randomness_verified=False)
