"""How much of a 24 h receipt deficit could the observed delays explain?

This intentionally favorable accounting experiment adds credit for ALL stale,
invalid and unconfirmed outcomes. It then adds hypothetical work to the same
denominator. No time is subtracted. Credits may overlap and may include time
already doing useful work. No causal or hardware upper bound is asserted.
"""
from pathlib import Path
import argparse,sys,json
from bisect import bisect_right
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import read,number,need,save,sha,encode
from prl_day import Log,verify as day_check,build as days,get,numeric,DAY,GOAL,WORK,TARGET,SCALE
SCHEMA='fixed-latency-scenarios/1'
def collect(raw,l,r):
    seq=[(t,k,lat) for p in raw for t,k,lat,_ in p['outcomes'] if l<t<=r]
    jobs=sorted(t for p in raw for t in p['jobs'] if l<t<=r)
    need(all(a[0]<=b[0] for a,b in zip(seq,seq[1:])),'event order')
    paid=[];other=[];restart=[]
    for t,k,lat in seq:
        if k in ('closed','error'):
            j=bisect_right(jobs,t)
            # Give even an overlapping interruption the full delay to
            # the next strictly later job second, plus 1 s for rounding.
            restart.append((jobs[j] if j<len(jobs) else r)-t+1)
        else:
            need(k in ('ok','stale','invalid') and number(lat),'reply units')
            (paid if k=='ok' else other).append(lat)
    return dict(job_count=len(jobs),outcomes=[len(paid),len(other),len(restart)],
        ok_ms=sum(paid),other_ms=sum(other),restart_credit_s=sum(restart))
def build(log,base):
    day_check(base)
    plan=base['plan'];p=plan['fixed']
    need(encode(days(log,p,plan['additional']))==encode(base),'day evidence')
    out=[]
    for t in range(p,log.left-1,-DAY):
        key=numeric(log.interval(t,t+DAY))
        data=collect(log.parts,t,t+DAY)
        out.append(dict(day=key,**data))
    need([x['day'] for x in sorted(out,key=lambda x:x['day'])]==base['disjoint_unordered'],'days')
    return dict(schema=SCHEMA,source=sha(encode(base)),fixed=out[0],
                disjoint_unordered=sorted(out,key=lambda x:x['day']))
def scenario(x):
    r=get(x['day'])
    need(set(x)=={'day','job_count','outcomes','ok_ms','other_ms','restart_credit_s'},'fields')
    o=r['accepted'];u=r['stale']+r['invalid'];err=r['errors'];z=x['job_count']
    need(all(number(v) for v in x['outcomes']+[x[k] for k in ('ok_ms','other_ms','restart_credit_s','job_count')])
         and x['outcomes']==[o,u,err] and r['seconds']==DAY and z>0 and
         err<=x['restart_credit_s']<=DAY*err and (o or not x['ok_ms']) and (u or not x['other_ms']),'event counts')
    # The most optimistic starting point already credits all candidate shares.
    n=o+u;measured=(o-r['unconfirmed'])*WORK
    cost=n*WORK;goal=GOAL*SCALE*DAY
    gap=r['unpaired_s']+r['session_gap_s']
    ms=(gap+x['restart_credit_s'])*1000+x['ok_ms']+x['other_ms']
    def estimate(job_ms):
        return cost+GOAL*(SCALE//1000)*(ms+job_ms*z)
    def rate(v):return v/(DAY*SCALE)
    deficit=max(0,goal-cost)
    return dict(confirmed_th=rate(measured),confirmed=o-r['unconfirmed'],target_shares=TARGET,
         all_replies=n,all_replies_th=rate(cost),missing_s=gap,latency_ms=x['ok_ms']+x['other_ms'],
         reconnect_s=x['restart_credit_s'],job_count=z,credited_ms=ms,
         credited_at_goal_th=rate(estimate(0)),extra_second_per_job_th=rate(estimate(1000)),
         reaches_with_credit=estimate(0)>=goal,reaches_plus_job=estimate(1000)>=goal,
         rate_on_credits_needed_th=deficit/(ms*(SCALE//1000)) if ms else None,
         extra_time_needed_s=deficit/(GOAL*SCALE),
         additional_s_per_job=max(0,goal-estimate(0))/(z*GOAL*SCALE))
def verify(doc,base):
    day_check(base)
    need(doc['schema']==SCHEMA and doc['source']==sha(encode(base)),'receipt reference')
    rows=doc['disjoint_unordered'];d=doc['fixed']
    need(rows and [v['day'] for v in rows]==base['disjoint_unordered'] and d in rows and
         d['day']==base['fixed']['outcomes'] and d['job_count']==base['fixed']['jobs'],'binding')
    q=base['fixed']['latency']
    need(d['outcomes'][0]==q['n'] and abs(q['mean']*q['n']-d['ok_ms'])<1e-6,'latency sum')
    return dict(fixed=scenario(d),days=[scenario(t) for t in rows])
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path)
    opt=p.parse_args();f=root/'prl_headroom.json';base=read(root/'production_days.json')
    if opt.source:
        v=build(Log(read(opt.source)),base);verify(v,base)
        if not f.exists():save(f,v,False)
        need(encode(read(f))==encode(v),'bound summary')
    r=verify(read(f),base)
    print(json.dumps(dict(fixed=r['fixed'],days=len(r['days']),
          max_even_with_extra_s=max(x['extra_second_per_job_th'] for x in r['days'])),allow_nan=False))

