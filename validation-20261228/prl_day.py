"""Privacy-filtered fixed-day evidence. Report wall time, display and accepted
work separately. No account, raw time series or real payout evidence exported.
"""
from pathlib import Path
from collections import Counter
import sys,argparse,json,bisect,math
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import fixed_time as fixed
from prl_review import require,read,Log,WORK,DAY,GOAL,SCALE,TARGET,rate,bounds,dist
FIELDS='seconds accepted stale invalid closed errors session_gap_s unpaired_s meter_seconds area_tenths unconfirmed'.split()
def numeric(r):return [r[k] for k in FIELDS]
def get(row):
    require(len(row)==len(FIELDS) and all(type(x) is int and x>=0 for x in row),'row shape')
    d=dict(zip(FIELDS,row,strict=True))
    require(d['unconfirmed']<=d['accepted'] and d['seconds']>0 and d['session_gap_s']+d['unpaired_s']+d['meter_seconds']==d['seconds'] and
         bool(d['area_tenths'])==bool(d['meter_seconds']) and d['errors']>=d['closed'],'time grid or error classes')
    return d
def decompose(row,model=False):
    d=get(row);s=d['seconds'];cover=d['meter_seconds']
    require(cover>0,'unobserved')
    met=d['area_tenths']/(10*cover)
    ack=rate(d['accepted'],s)
    all_work=rate(d['accepted']+d['stale']+d['invalid'],s)
    # This is an accounting identity. The residual includes variance, device
    # operation, work outside meter coverage and unobserved service effects.
    pieces=dict(goal_to_display=GOAL-met,uncovered_if_constant=met*(s-cover)/s,
             residual=met*cover/s-all_work,recorded_rejections=all_work-ack)
    require(abs(sum(pieces.values())-(GOAL-ack))<1e-8,'accounting')
    want=(GOAL*SCALE*s+WORK-1)//WORK
    return dict(accepted_th=ack,display_th=met,all_receipts_th=all_work,seconds=s,
        additional_needed=max(0,want-d['accepted']),count_target=want,
        measured_fraction=ack/GOAL,display_lift_pct=100*(GOAL/met-1),
        accepted_lift_pct=100*(GOAL/ack-1) if ack else None,
        modeled_95_th=bounds(d['accepted'],s) if model else None,components=pieces,
        confirmed=d['accepted']-d['unconfirmed'],unconfirmed=d['unconfirmed'],
        confirmed_th=rate(d['accepted']-d['unconfirmed'],s),
        pending=(s==DAY and d['accepted']-d['unconfirmed']<TARGET<=d['accepted']),
        passed_day=(s==DAY and d['accepted']-d['unconfirmed']>=TARGET))
def equal_amount(n,d):
    # Smallest predicted arithmetic rate which, with a given fixed loss,
    # would deliver 400 units/s. Never applied to already accepted receipts.
    require(type(n)==type(d)==int and 0<=n<d,'loss')
    return GOAL*d/(d-n)
def sufficient(p):
    # Exact conditional planning figure for independent Poisson arrivals at
    # a stationary rate, using ALL seconds. Does not change the official goal.
    require(0<p<1,'p')
    k=TARGET-1
    def probability(x):
        s=1.
        for i in range(1,k+1):s=1.+s*i/x
        return -math.expm1(math.log(s)-x+k*math.log(x)-math.lgamma(k+1))
    lo=.9*k;hi=1.3*k
    require(probability(lo)<p<probability(hi),'probability range')
    for j in range(55):
        mid=(lo+hi)/2
        if probability(mid)<p:lo=mid
        else:hi=mid
    return rate(hi)
def exposure(log,t0):
    require(log.left<=t0 and t0+DAY<=log.right,'fixed endpoint unobserved')
    v=log.interval(t0,t0+DAY,True)
    hours=[numeric(log.interval(t0+j*3600,t0+(j+1)*3600)) for j in range(24)]
    # Preserve the 24 hourly accounting identities without a public chronology.
    return dict(outcomes=numeric(v),hours_unordered=sorted(hours),latency=v['accepted_latency_ms'],
                sessions=v['sessions'],versions=v['versions'],jobs=v['jobs'])
def build(log,primary,extra,demo=False):
    require(log.binding is not None,'private input seal required')
    token=fixed.require_plan(log.binding,log.binding['epoch'],primary,extra,demo)
    out=dict(schema='prl-complete-days-2',work=WORK,fields=FIELDS,plan=fixed.plan_fields(token),
       fixed=exposure(log,primary),overlap=exposure(log,extra),difference_s=extra-primary,
       leaving=numeric(log.interval(primary,extra)),entering=numeric(log.interval(primary+DAY,extra+DAY)))
    days=[]
    for r in range(primary+DAY,log.left+DAY-1,-DAY):
        days.append(numeric(log.interval(r-DAY,r)))
    out['disjoint_unordered']=sorted(days)
    return out
def summed(rows):return [sum(v) for v in zip(*rows,strict=True)]
def verify(out,demo_id=None):
    require(out['schema']=='prl-complete-days-2' and type(out['work']) is int and out['work']==WORK
        and out['fields']==FIELDS and out.get('plan')==fixed.plan_fields(demo_id or fixed.TOKEN)
        and type(out['difference_s']) is int and out['difference_s']==2355,'day definition')
    ans={}
    for key in ['fixed','overlap']:
        q=out[key];a=get(q['outcomes']);h=q['hours_unordered']
        require(len(h)==24 and all(get(row)['seconds']==3600 for row in h) and h==sorted(h)
           and summed(h)==q['outcomes'] and a['seconds']==DAY,'24-hour totals')
        require(a['accepted']==q['latency']['n'] and q['sessions']>0 and q['jobs']>0 and q['versions'],'input data')
        scores=[row[1] for row in h]
        r=decompose(q['outcomes'],True)
        avg=sum(scores)/len(scores)
        r.update(hour_counts=dist(scores),hour_rate=dist([rate(k,3600) for k in scores]),
          hour_goal_hits=sum(x*WORK>=GOAL*SCALE*3600 for x in scores),
          dispersion=sum((u-avg)**2 for u in scores)/(23*avg) if avg else None)
        ans[key]=r
    a=out['leaving'];b=out['entering']
    require(get(a)['seconds']==get(b)['seconds']==out['difference_s'] and
      summed([out['fixed']['outcomes'],b])==summed([out['overlap']['outcomes'],a]),'rolling window identity')
    days=out['disjoint_unordered']
    require(out['fixed']['outcomes'] in days and days==sorted(days) and all(get(r)['seconds']==DAY for r in days),'disjoint')
    ans['disjoint']=decompose(summed(days))
    ans['disjoint'].update(n=len(days),passed=sum(r[1]-r[-1]>=TARGET for r in days),best=rate(max(r[1] for r in days)))
    ans['planning']=dict(ideal=GOAL,assuming_2_percent_lost=equal_amount(2,100),poisson_95pct_day=sufficient(.95))
    return ans
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('aggregate',type=Path);p.add_argument('--source',type=Path)
    p.add_argument('--fixed',type=int);p.add_argument('--additional',type=int)
    q=p.parse_args()
    if q.source:
        d=build(Log(read(q.source)),q.fixed,q.additional);verify(d)
        if not q.aggregate.exists():
            with q.aggregate.open('xb') as f:f.write(json.dumps(d,sort_keys=True,allow_nan=False,separators=(',',':')).encode())
        require(json.loads(q.aggregate.read_bytes())==d,'different report')
    print(json.dumps(verify(json.loads(q.aggregate.read_bytes())),indent=2))
