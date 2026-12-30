"""Separate accepted receipts, unconfirmed local receipts, and pending submits."""
from pathlib import Path
import sys,json,bisect
from collections import Counter
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import notice_read as nr
from stream_protocol import need,number,read,encode,sha,NS
import prl_review as pr,prl_overlap as pm,power_window as pw
FILE=HERE/'prl_notices.json'
UNIT=2**53
DAY=86400
LIMIT=400*10**12
def target(s):return (LIMIT*s+UNIT-1)//UNIT
def groups(meta):
    d=meta;a=d['meter'];end=d['right'];epoch=d['version']
    bounds={'fixed':(d['fixed'],d['fixed']+DAY),'recovery':(d['recovery'],d['recovery']+DAY),
            'sample3':(a,a+10800),'latest':(end-DAY,end),'version':(epoch,end),
            'power':(a,a+d['hours']*3600)}
    if end>=epoch+DAY:bounds['first']=(epoch,epoch+DAY)
    if end>=a+23*3600:bounds['latter']=(a-3600,a+23*3600)
    return bounds
def account(log,entries,start,end):
    r=log.interval(start,end)
    rows=[v for v in entries if start<v[0]<=end]
    kinds=Counter(v[1]for v in rows)
    pending=sum(v[2]for v in rows);writer=sum(v[3]for v in rows)
    need(r['closed']==kinds['auth_closed']+kinds['closed']and
         r['errors']-r['closed']==kinds['auth_timeout']+kinds['other'],'same errors')
    ok=r['accepted'];n=r['confirmed']
    return dict(seconds=end-start,accepted=ok,confirmed=n,lag=ok-n,stale=r['stale'],
                invalid=r['invalid'],errors=r['errors'],auth_timeout=kinds['auth_timeout'],
                auth_closed=kinds['auth_closed'],other_warning=kinds['warning'],unknown=kinds['unknown'],
                ack=pending,writer=writer,optimistic=ok+pending+writer,need=target(end-start))
def timeline(base,folder):
    d=base
    raw=read(folder/'mining.json.gz')
    events=nr.check(d,raw)
    plan=read(folder/'plan.json');end=read(folder/'endpoint.json')
    need(plan['epoch']==d['epoch']+d['version'] and plan['meter_begin']==d['epoch']+d['meter'] and
         end['utc']==d['epoch']+d['right']and end['hours']==d['hours']>=3,'aligned plans')
    sessions=[z for z in raw['parts'] if z['jobs']]
    need(all(z['jobs']or(z['first']==z['last']and not z['reports']and not z['outcomes'])
             for z in raw['parts']),'empty sessions')
    log=pr.Log(dict(raw,parts=sessions))
    return log,events
def incident(d,folder,log,entries):
    a=d['meter'];stop=a+10800
    marks=[t for t,k,p,w in entries if a<t<=stop and k=='unknown'and p>0]
    need(len(marks)==1,'notice used for the case')
    t=marks[0]
    segment=[v for v in log.parts if v['first']<t<v['last']]
    need(len(segment)==1 and segment[0]['version']=='2.24.0','single session')
    s=segment[0]
    def surrounding(h):
        i=bisect.bisect_left(h,t)
        need(0<i<len(h) and h[i]>t,'surrounding events')
        return [t-h[i-1],h[i]-t]
    jobs=s['jobs'];ok=[u for u,k,*rest in s['outcomes']if k=='ok']
    around=surrounding(jobs);acks=surrounding(ok)
    width=around[1]
    need(s['first']<=a<=t-width<t<t+2*width<=stop<=s['last'],'within the first three hours')
    times=[z-t for z,k,x,y in entries if t<z<=t+width and k=='auth_timeout']
    meta=read(folder/'meter/method.json')
    power=[u for u in pm.table(folder/'meter/power.csv',pm.NVML)
           if u[3]<=(stop+d['epoch']+12)*NS-meta['utc_origin_ns']]
    pw.guard(power,meta,NS,False)
    walls=[meta['utc_origin_ns']+z[15]-(d['epoch']+t)*NS for z in power]
    need(walls==sorted(walls) and not pm.chronology(power[:bisect.bisect_right(walls,(stop-t)*NS)],15,3)[1],'wall ordering')
    import csv
    with (folder/'status.csv').open(encoding='ascii',newline='') as stream:
        api=[(int(v['utc_ns'])-(d['epoch']+t)*NS,int(v['ok']))for v in csv.DictReader(stream)]
    def band(l,r):
        n=bisect.bisect_right(walls,l*NS);m=bisect.bisect_right(walls,r*NS)
        sub=power[n:m]
        checks=[k for y,k in api if l*NS<y<=r*NS]
        need(sub and all(v[5]==v[6]==400000 for v in sub),'power setting')
        # One extra second on either side of each event for the log resolution.
        lo,_=pw.endpoints((l-1)*NS,walls,power);_,hi=pw.endpoints((l+1)*NS,walls,power)
        i,_=pw.endpoints((r-1)*NS,walls,power);_,j=pw.endpoints((r+1)*NS,walls,power)
        need(lo<hi<i<j and all(power[k][0]==power[k-1][0]+1 for k in range(lo+1,j+1)),'power bracket')
        e0=power[i][4]-power[hi][4];e1=power[j][4]-power[lo][4]
        need(0<e0<=e1,'energy order')
        return [len(sub),sum(z[7]<300000 for z in sub),sum(z[11]<90 for z in sub),
                len(checks),checks.count(0),sum(l<x-t<=r for x in jobs),
                sum(l<x-t<=r for x in ok),e0,e1]
    profile=[band(v*width,(v+1)*width)for v in (-1,0,1)]
    # All sub-300W runs in this fixed 3-hour view. Report lengths, not timestamps.
    import itertools
    first=[z for z,j in zip(power,walls)if (a-t)*NS<j<=(stop-t)*NS]
    runs=[sum(1 for _ in it)for kind,it in itertools.groupby(first,lambda v:v[7]<300000)if kind]
    # Alternative cutoffs are diagnostic and selected after seeing the data.
    levels=[100,200,250,300,350,380]
    counts=[[level,sum(z[7]<1000*level for z in first),
             sum(z[7]<1000*level and 0<y<=width*NS for z,y in zip(power,walls))] for level in levels]
    return dict(width=width,job=around,ok=acks,timeout_gaps=[y-x for x,y in zip([0]+times,times+[width])],
                low_runs=runs,profile=profile,thresholds=counts,resolution_seconds=1)
def generate(folder,sidecar):
    d=read(sidecar);log,events=timeline(d,folder)
    rows={k:account(log,events,*u)for k,u in groups(d).items()}
    return dict(schema='submit-notices-1',unit=UNIT,target=400,settlement=None,rows=rows,
                incident=incident(d,folder,log,events))
def frozen(data):
    inc=data['incident']
    profile={k:inc[k] for k in ('width','profile','thresholds','resolution_seconds')}
    profile.update(low_samples=sum(inc['low_runs']),runs=len(inc['low_runs']))
    return dict(data,incident=profile,rows={k:data['rows'][k]for k in ('fixed','recovery','sample3')})
def verify(x,only=True):
    need(x['schema']=='submit-notices-1'and x['unit']==UNIT and x['target']==400 and x['settlement']is None,'scope')
    z=x['rows']
    if only:need(set(z)=={'fixed','recovery','sample3'},'frozen sets')
    for k,r in z.items():
        need(all(number(v)for v in r.values()) and r['accepted']==r['confirmed']+r['lag'] and
             r['accepted']+r['writer']+r['ack']==r['optimistic'] and r['ack']+r['writer']>=r['unknown']
             and r['need']==target(r['seconds']) and r['errors']>=r['auth_timeout']+r['auth_closed'],'integer totals')
    ref=read(nr.ROOT/'day_replacement.json')
    for key in ['fixed','recovery']:
        u=ref['rows'][key]
        need(z[key]['seconds']==DAY and all(z[key][i]==u[i]for i in ['accepted','confirmed','invalid','stale']),
             'fixed comparison')
    w=z['sample3'];c=x['incident'];s=c['width']
    need(w['seconds']==10800 and s>2 and c['resolution_seconds']==1,'timing')
    if only:
        need(set(c)=={'width','profile','thresholds','resolution_seconds','low_samples','runs'}
             and 1<=c['runs']<=c['low_samples'],'aggregate only')
    else:
        need(len(c['timeout_gaps'])==w['auth_timeout']+1 and sum(c['timeout_gaps'])==s==c['job'][1] and
             all(number(k)for k in c['timeout_gaps']),'timed recovery')
    need(set(c['thresholds'][k][0]for k in range(6))=={100,200,250,300,350,380},'sensitivity')
    need(len(c['profile'])==3 and all(len(row)==9 and all(number(v)for v in row)and
         max(row[1:3])<=row[0] and row[4]<=row[3]and 0<row[7]<=row[8]for row in c['profile']),'brackets')
    need(all(v<=w and 0<=u<=v and u<=z<=w and a<b
             for (a,v,u),(b,w,z) in zip(c['thresholds'],c['thresholds'][1:])),'nesting')
    count=next((v,u)for level,v,u in c['thresholds']if level==300)
    need(count==((c['low_samples']if only else sum(c['low_runs'])),c['profile'][1][1]) and sum(v[1]for v in c['profile'])==count[0],'low samples')
    return x
if __name__=='__main__':
    q=verify(read(FILE))
    if len(sys.argv)>1:
        d=verify(generate(Path(sys.argv[1]),Path(sys.argv[2])),False)
        need(q==frozen(d),'replay')
    print('Notices and receipt counts kept separate. No independent settlement.')
