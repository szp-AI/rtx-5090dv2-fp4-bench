"""In-memory R134 tests. Deliberately recompute the outer digest after each edit."""
from pathlib import Path
from copy import deepcopy
from collections import defaultdict,Counter
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base134 import need,sha,enc,large,split,window,prior,p
import events134 as ev, test132 as t
def reject(fn,*args,why=None):
    try:fn(*args)
    except (ValueError,KeyError) as ex:
        if why is not None:need(str(ex)==why,'wrong reason')
        return 1
    raise AssertionError('failed to reject')
def retime(v,d):
    # Synthetic fixtures only. Never adjust measurements. Rebuild the two
    # score digests with the former panel order and the realistic event grid.
    k=v['stage']
    if k not in p.ACTIVE:return v
    for r in d['rows']:r['event_ns']=ev.event_value(r['event_ns'])
    rows=[r for r in d['rows'] if r['phase'] in ('plain','draw')]
    if k=='trial':computed=t.effects101.analyze(rows,v['usable'])
    else:
        n=p.ACTIVE[k][0]
        model=t.effects106 if k==106 else t.assess113
        computed=model.analyze(rows[:n],rows[n:],v['usable'])
    out=dict(v,vectors=[p.elapsed(r)for r in rows],scoring=sha(enc(computed)))
    p.recover(k,out)
    return out
def build():
    x=t.test118.example()
    x.update(t.test130.sample())
    small,negative,_=t.make()
    picked={};off={}
    for k,v in small.items():
        d=(large.r if type(k) is int else split.r).unpack(x[k][0])
        picked[k]=ev.expand(retime(v,d),d)
        if k in negative:off[k]=ev.expand(retime(negative[k],d),d)
    return picked,off
def example(on,off,chosen):
    result=[]
    for k in window.PRIORITY:
        result.append(on[k] if k not in off or k==chosen else off[k])
        if k==chosen:break
    return ev.pack(result)
def balanced_pairs(v):
    rows,_=p.recover(106,v)
    block=defaultdict(list)
    for j,row in enumerate(rows[:768]):block[j//64,row['tag']].append(j)
    need(len(block)==96 and all(len(x)==8 for x in block.values()),'repeated cells')
    return [(r[0],r[6]) for r in block.values()]
def paired(on,off):
    allrows=example(on,off,106)
    report,old=ev.read(allrows)
    groups=balanced_pairs(old['records'][2])
    need((0,49) in groups,'matched pair')
    for cells in ([(0,49)],groups):
        corrupt=deepcopy(allrows['records'])
        tim=corrupt[-1]['vectors']
        legacy=deepcopy(old['records'])
        shown=legacy[-1]['vectors']
        for i,j in cells:
            for vect,off0 in ((tim,30),(shown,0)):
                delta=100006 if len(cells)==1 else 100008
                vect[i+off0][4]+=delta
                vect[j+off0][4]-=delta
                need(all(ev.representable(vect[z+off0][4])for z in (i,j)),'representable paired edits')
        need(sum(ev.violation(z[2],z[4]) for z in tim)==len(cells),'independent excess')
        before=prior.pack(legacy)
        need(enc(prior.read(before))==enc(prior.read(old)) and old['timing_digest']!=before['timing_digest'],'R132 counterexample')
        reject(ev.legacy,before,why='visible event excess')
        reject(ev.read,ev.pack(corrupt),why='recomputed event excess')
    return len(groups)
def single(v):
    k=v['stage'];z=deepcopy(v)
    label=ev.phases(k)
    failures=0
    def alter(key,i,value):
        old=z[key][i];z[key][i]=value
        count=reject(ev.reduce_full,z)
        z[key][i]=old
        return count
    for phase in ev.PHASES:
        i=label.index(phase);r=z['vectors'][i]
        last=(1000*r[2]+2000000)//999
        need(1<last<1199999999,'edge')
        below=[u for u in range(last,last-160,-1) if ev.representable(u)][:2]
        need(len(below)==2,'lower events')
        for u in below:
            z['vectors'][i]=r[:4]+[u]+r[5:]
            need(ev.reduce_full(z)[1]['total']==0,'lower and equality')
        z['vectors'][i]=r
        high=next(u for u in range(last+1,last+160) if ev.representable(u))
        bad=r[:4]+[high]+r[5:]
        failures+=alter('vectors',i,bad)
        z['vectors'][i]=bad
        failures+=reject(ev.reduce_full,dict(z,event_excess=1,usable=True))
        checked=ev.reduce_full(dict(z,event_excess=1,usable=False))[1]
        need(checked['by_phase'][phase]==checked['total']==1,'diagnostic')
        z['vectors'][i]=r
    j=label.index('draw')
    a,b=z['draw_intervals'][0]
    for bad in ([0,b],[a,z['vectors'][j][0]],[b+1,b],[True,b],[],[a,b,1]):
        failures+=alter('draw_intervals',0,bad)
    if k=='trial':
        failures+=reject(ev.reduce_full,dict(z,submit_durations=[]))
        failures+=reject(ev.reduce_full,dict(z,nomination=[a,b]))
    else:
        failures+=alter('submit_durations',0,0)
        failures+=alter('submit_durations',0,z['vectors'][0][3]+1)
        failures+=reject(ev.reduce_full,dict(z,nomination=[a,b]))
    for key,value in (('observed_end_ns',120000000000),('polls',14),('event_excess',True),
                       ('draw_intervals',z['draw_intervals'][:-1]),('vectors',z['vectors'][1:])):
        failures+=reject(ev.reduce_full,dict(z,**{key:value}))
    for idx,value in enumerate([11900000000,0,1400000000,0,1200000000,0]):
        r=z['vectors'][0].copy();r[idx]=value
        failures+=alter('vectors',0,r)
    return failures
def grid():
    # Walk the 1 ns interval of interest plus both sides of all relevant
    # exponent boundaries. Negative tests cover invalid types separately.
    ranges=[(30500000,30540740)]
    ranges.extend((n-2048,n+2048) for n in (1000000<<i for i in range(11)))
    ranges.extend([(1,4097),(1199995903,1199999999)])
    out=[]
    for a,b in ranges:
        raw=bytes(int(ev.representable(t)) for t in range(a,b+1))
        out.append([a,b,len(raw)-sum(raw),sha(raw)])
    need(out[0][2]==19381,'time band')
    need(not any(ev.representable(t)for t in (True,0,-1,1.0,'5',None,1200000000)),'types or range')
    need(ev.event_value(30500001)==30500002,'example')
    return out
def check_grid(rows,selected):
    records=deepcopy(rows['records'])
    key=records[-1]
    phases=ev.phases(selected)
    for phase in ev.PHASES:
        r=key['vectors'][phases.index(phase)]
        real=r[4]
        r[4]=next(v for v in range(real+1,real+8)if not ev.representable(v))
        need(not ev.violation(r[2],r[4]),'other timing requirement')
        reject(ev.read,ev.pack(records),why='event cannot come from FP32 milliseconds')
        r[4]=real
def run():
    on,off=build()
    entries=[]
    for selected in (106,'trial',113,None):
        d=example(on,off,selected)
        report,reduced=ev.read(d)
        if selected is not None:check_grid(d,selected)
        need(report['selected_stage']==selected and report['continuous_result'] is None,'exit')
        old=ev.legacy(reduced)
        need(not old['complete'] and all(r['visible_excess']==0 for r in old['checks']),'visible')
        entries.append((d,report['clock_checks']))
    bad=paired(on,off)
    count=sum(single(on[k]) for k in p.ACTIVE)
    need(not ev.violation(29968000,30000000) and ev.violation(29968000,30000001),'exact boundary')
    checks=entries[-1][1]
    need(sum(r['checked'] for r in checks)==5166 and sum(r['draws'] for r in checks)==3168,'scope')
    return dict(kind='CPU regression',exits=entries,offset_pairs=bad,rejected=count,grid=grid())
if __name__=='__main__':
    d=run()
    if sys.argv[1:]==['--pipe']:print(enc(d).decode())
    else:
        need(len(sys.argv)==1,'mode')
        print('4 synthetic exits, 5166 rows, 3168 draws. Rejected changes',d['rejected'],'and paired edits 1 /',d['offset_pairs'])
