"""Matched passive display and same-engine observations. Counts are diagnostic only.
Call with a validated, fixed static-difficulty miner status table and a separate
pair of performance counter streams on one verified engine. No inference of work
from utilization. All sums in the serialized output stay exact.
"""
NS=10**9
GROUPS='low','middle','high'
def need(ok):
    if not ok:raise ValueError('paired observation invariant')
def boundaries(samples,periods):
    need(type(periods)is int and periods>0 and periods%4==0)
    d={};prev=None
    for r in samples:
        need(len(r)==8 and all(type(x)is int for x in r))
        k,off,t,span,*usage=r
        need(0<=k<=6*periods and t>=0 and 0<=span and all(0<=x<10**11 for x in usage))
        need(k>0 or t==0)
        if prev is not None:need(prev[0]<k and prev[2]+prev[3]<t)
        d[k]=r;prev=r
    return d
def usable(data):
    if any(r is None for r in data):return False
    if any(abs(r[1])>NS//5 or r[3]>NS//10 for r in data):return False
    for a,b in zip(data,data[1:]):
        diff=b[2]-a[2]-5*NS
        if abs(diff)>NS//5 or abs(b[1]-a[1]-diff)>NS//20:return False
    return True
def live(r,due):
    if r is None or r['ok']!=1 or r['pool_online']!=1:return False
    need(all(type(r[x])is int and r[x]>=0 for x in
        'ok pool_online utc_ns mono_ns finished_ns uptime accepted invalid hps share_work'.split()))
    need(r['finished_ns']>=r['mono_ns'] and r['share_work']==2**53 and r['hps']>0)
    return abs(r['utc_ns']-due)<=NS//5 and r['finished_ns']-r['mono_ns']<=NS//2
def eligible(a,b,due):
    return (live(a,due) and live(b,due+30*NS) and
            all(a[k]<=b[k] for k in ('uptime','accepted','invalid')) and
            abs(b['utc_ns']-a['utc_ns']-b['mono_ns']+a['mono_ns'])<=NS//20)
def classify(other):
    return 'low' if other<=6_000_000 else 'high' if other>=18_000_000 else 'middle'
def stratify(rows,side):
    def category(r):return classify(r[side][1])
    labels=[category(r) if r else None for r in rows]
    out={}
    for group in GROUPS:
        within=[r for i,r in enumerate(rows) if labels[i]==group]
        stable=[rows[t+3] for t in range(0,len(rows),4) if labels[t:t+4]==[group]*4]
        rates=[r['last']for r in within]
        out[group]=dict(periods=len(within),main=sum(r[side][0]for r in within),
            other=sum(r[side][1]for r in within),hps=str(sum(rates)),min=min(rates,default=None),
            max=max(rates,default=None),stable=len(stable),stable_hps=str(sum(r['last'] for r in stable)),
            accepted=sum(r['received'] for r in within),invalid=sum(r['bad']for r in within))
    return out,labels
def study(samples,status,*,begin,first,periods):
    need(all(type(v)is int and v>=0 for v in (first,begin)))
    series=boundaries(samples,periods)
    states={}
    for r in status:
        k=r['n'];need(type(k)is int and k>=0 and k not in states)
        states[k]=r
    rows=[];discard={'counters':0,'status':0,'both':0}
    for i in range(periods):
        v=[series.get(k)for k in range(i*6,i*6+7)]
        x=states.get(first+i);y=states.get(first+i+1)
        read=usable(v);good=eligible(x,y,(begin+i*30)*NS)
        if not (read and good):
            discard['status' if read else 'counters' if good else 'both']+=1
            rows.append(None)
            continue
        totals=[sum(r[j]for r in v[1:])for j in range(4,8)]
        rows.append(dict(A=totals[:2],B=totals[2:],last=y['hps'],
                       received=y['accepted']-x['accepted'],bad=y['invalid']-x['invalid']))
    a,g=stratify(rows,'A');b,h=stratify(rows,'B')
    used=sum(r is not None for r in rows)
    need(used+sum(discard.values())==periods)
    return dict(schema='same-3d-1',periods=periods,readings=len(series),valid=used,rejected=discard,
        disagree=sum(i!=j for i,j in zip(g,h,strict=True)),A=a,B=b,
        enough=all(side[key]['periods']>=10 for side in (a,b)for key in ('high','low')))
