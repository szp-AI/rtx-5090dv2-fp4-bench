"""Does the numerical pool ping stream identify distinct reply delays?
Offline only. No usernames, network calls, or absolute calendar information in the output.
"""
import csv,sys,collections,itertools
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/'public')]
from stream_protocol import read,encode,need,sha
import prl_review as pr, fixed_time as ft
OUTPUT=HERE/'reply_delay.json'
PLAN='a99adf8b19ff71c21eaccf5d884811c61c65e0963dfa1c241ba728f1e0a94f72'
W=2**53
D=86400
H=10**12
E=(0,50,1000)
APIFIELDS='n mono_ns finished_ns utc_ns ok uptime accepted invalid hps share_work eta_ms effort_bp fee_bp power_w temp_C util core_mhz mem_mhz ping_ms pool_online last_share_utc'.split()
def ceil(x,y):return -(-x//y)
def force(a,b,e):
    # Latencies in milliseconds, one millisecond of rounding allowance per event.
    ta,la=a;tb,lb=b
    need(ta<=tb and min(la,lb)>=0,'ordered pair')
    delta=(tb-ta)*1000
    w=1000+2*e
    return max(0,min(la-1,lb-1,la-1+delta-w,lb-1-delta-w))
def pairs(events,e):
    # Maximize a certified discount over ordered disjoint index intervals.
    # No claim of maximizing over arbitrary overlapping index spans.
    dp=[0];peak=n=0
    for j,z in enumerate(events):
        best=dp[-1]
        for i in range(j-1,-1,-1):
            y=events[i]
            if (z[0]-y[0])*1000+1000+2*e>=z[1]-1:break
            diff=force(y,z,e)
            if diff:
                peak=max(peak,diff);n+=1;best=max(best,dp[i]+diff)
        dp.append(best)
    return [n,peak,dp[-1]]
def pool(packets):
    waits=[];raw=collections.Counter()
    sums={e:[0,0,0] for e in E}
    for stream in packets:
        a=[]
        for t,kind,lat,eff in stream:
            if kind not in ('ok','stale','invalid'):continue
            raw[kind]+=1
            if lat is not None:
                need(type(lat) is int and lat>=0,'latency')
                waits.append(lat)
                a.append((t,lat))
        need(a==sorted(a,key=lambda v:v[0]),'order')
        for e in E:
            n,peak,discount=pairs(a,e)
            vals=sums[e]
            vals[0]+=n;vals[1]=max(vals[1],peak);vals[2]+=discount
    waits.sort()
    n=len(waits)
    need(n>0,'measurable replies')
    bound=sum(waits)+n-sums[E[-1]][2]
    return dict(accepted=raw['ok'],stale=raw['stale'],invalid=raw['invalid'],timed=n,unknown=sum(raw.values())-n,
        total_ms=sum(waits),long_count=sum(x>=1000 for x in waits),quantile_ms=[waits[ceil(n*p,100)-1] for p in [50,95,99,100]],
        force=[sums[e] for e in E],max_wait_ms=bound)
def stats(log,left,right):
    need(log.left<=left<right<=log.right,'counter coverage')
    sec=right-left
    r=pool([[v for v in p['outcomes'] if left<v[0]<=right] for p in log.parts])
    actual=log.interval(left,right)
    need([r[k] for k in ['accepted','invalid','stale']]==[actual[k] for k in ['accepted','invalid','stale']],'event counts')
    n=actual['confirmed'];budget=r['max_wait_ms']
    need(0<budget<sec*1000,'wait envelope')
    return dict(**r,seconds=sec,confirmed=n,goal=ceil(sec*400*H,W),base_milli=n*W*1000//(sec*H),
        grant_milli=ceil(n*W*1000+400*H*budget,sec*H),pause_milli=ceil(n*W*10**6,(sec*1000-budget)*H),
        required_ms=max(0,ceil((400*H*sec-n*W)*1000,400*H)))
def sampled(records,p,ref,a,b):
    events=p['outcomes']
    hits=[(j,r) for j,r in enumerate(events) if r[1]=='ok']
    latest=set();inside=set();matches=after=old=valid=stable=same=align=long_pings=ping_total=0
    total=0;ages=[];previous=None;others=0
    for row in records:
        if int(row['utc_ns'])>=b*10**9:continue
        need(int(row['n'])==total and a*10**9<=int(row['utc_ns']),'API time')
        total+=1
        if int(row['ok'])!=1:continue
        valid+=1
        q={k:int(v) for k,v in row.items()}
        need(1<=q['accepted']<=len(hits) and q['share_work']==W,'accepted at sample')
        idx,z=hits[q['accepted']-1]
        mark=ref+z[0];timestamp=q['utc_ns']//10**9
        ping_total+=q['ping_ms'];long_pings+=q['ping_ms']>=1000
        latest.add(q['accepted'])
        if a<mark<=b:inside.add(q['accepted'])
        align+=q['last_share_utc']==mark
        ages.append(timestamp-mark)
        need(-1<=ages[-1] and ages[-1]<=q['uptime']+1,'latest share time')
        if q['ping_ms']==z[2]:
            matches+=1
            if timestamp-mark>=60:old+=1
        else:
            # Only a possible match; a stale reply is not an accepted share.
            k=idx+1;possible=False
            while k<len(events):
                t,kind,delay,_=events[k]
                if t+ref>timestamp or kind=='ok':break
                if kind=='stale' and delay==q['ping_ms']:possible=True
                k+=1
            if possible:after+=1
            else:others+=1
        if previous:
            need(previous[0]<=q['accepted'],'monotone counter')
            same+=previous[0]==q['accepted']
            stable+=previous[0]==q['accepted'] and previous[1]==q['ping_ms']
        previous=q['accepted'],q['ping_ms']
    need(total==(b-a)//30 and valid and valid==matches+others+after,'all slots')
    return dict(seconds=b-a,slots=total,valid=valid,aligned=align,distinct=len(latest),inside=len(inside),
        lagged=sum(age>=60 for age in ages),lagged_equal=old,mean_age_floor=sum(ages)//valid,
        long_pings=long_pings,ping_total=ping_total,repeat=same,repeat_constant=stable,equal=matches,other_stale=after,neither=others)
def generate(folder,snap,full=False):
    base=read(folder/('histextra.json.gz' if (folder/'histextra.json.gz').is_file() else 'mining.json.gz'))
    bind=ft.verify(base,True);ft.require_plan(bind,bind['epoch'],*ft.OFFSETS)
    initial=pr.Log(base)
    need(sha((snap/'plan.json').read_bytes())==PLAN,'frozen plan')
    plan=read(snap/'plan.json');finish=read(snap/'endpoint.json')
    epoch=bind['epoch'];start=ceil(read(folder/'follow/meter/method.json')['utc_origin_ns'],10**9)+5
    ref=max(p['first']+epoch for p in initial.parts if p['first']+epoch<=start-D)
    payload=read(snap/'mining.json.gz')
    for p in payload['parts']:
        if not p['jobs']:need(not p['reports'] and not p['outcomes'] and p['last']==p['first'],'empty')
    log=pr.Log(dict(payload,parts=[p for p in payload['parts'] if p['jobs']]))
    now=finish['utc'];a=plan['meter_begin'];h=(now-a)//3600 if full else 6
    b=a+h*3600
    need(a<b<=now<=log.right+ref<=now+96 and 6<=h<=23,'snapshot')
    with (snap/'status.csv').open('r',encoding='ascii',newline='') as f:
        records=csv.DictReader(f);need(records.fieldnames==APIFIELDS,'API fields')
        part=[p for p in log.parts if p['first']+ref<=a and p['last']+ref>=b]
        need(len(part)==1 and part[0]['version']=='2.24.0','one continuous process')
        api=sampled(records,part[0],ref,a,b)
    sets=dict(fixed=stats(initial,ft.PRIMARY,ft.PRIMARY+D),recovery=stats(log,start-ref,start+D-ref),
              sample=stats(log,a-ref,b-ref))
    if full:
        for name,(l,r) in zip(['version','last'],plan['windows'],strict=True):
            if now>=r:sets[name]=stats(log,l-ref,r-ref)
    return dict(format='reply-lag-1',padding_ms=list(E),rounding_ms=1,settled=None,
        history=pool([p['outcomes']for p in initial.parts]),api=api,sets=sets)
def verify(q):
    need(q['format']=='reply-lag-1' and q['settled'] is None and q['padding_ms']==list(E)
         and q['rounding_ms']==1,'identity')
    a=q['api'];s=q['sets']['sample']
    need(6*3600<=a['seconds']==s['seconds']==a['slots']*30<=23*3600,'exposure')
    need(a['valid']==a['equal']+a['other_stale']+a['neither']<=a['slots'] and
        0<=a['lagged_equal']<=min(a['lagged'],a['equal']) and 0<=a['inside']<=min(a['distinct'],s['accepted'])
        and a['repeat_constant']<=a['repeat']==a['valid']-a['distinct'],'samples')
    need(0<=a['aligned']<=a['valid'] and 0<=a['long_pings']<=a['valid'] and
         a['ping_total']>=a['long_pings']*1000,'reported delays')
    for v in [q['history'],*q['sets'].values()]:
        need(v['timed']+v['unknown']==v['accepted']+v['stale']+v['invalid'],'latencies')
        need(sorted(v['quantile_ms'])==v['quantile_ms'] and len(v['quantile_ms'])==4 and
             0<=v['long_count']<=v['timed'] and 1000*v['long_count']<=v['total_ms'],'quantiles')
        need(len(v['force'])==len(E) and all(0<=p<=u and (n==0)==(p==0)==(u==0) for n,p,u in v['force'])
             and all(r>=t for u in zip(*v['force']) for r,t in zip(u,u[1:])),'overlap bounds')
        need(v['max_wait_ms']==v['total_ms']+v['timed']-v['force'][-1][-1],'discount')
    for label,v in q['sets'].items():
        n,t,b=v['confirmed'],v['seconds'],v['max_wait_ms']
        need(0<=n<=v['accepted'] and 0<b<t*1000 and v['goal']==ceil(400*t*H,W),'demand')
        need(label=='sample' or t==D,'day size')
        need(v['base_milli']==n*W*1000//(t*H) and v['pause_milli']==ceil(n*W*10**6,(t*1000-b)*H)
            and v['grant_milli']==ceil(n*W*1000+400*b*H,t*H)
            and v['required_ms']==max(0,ceil(t*1000*400*H-1000*n*W,400*H)),'hypotheses')
    return q
def tests():
    # Exhaust extrema and interior positions of both end buckets, even reversed actual order.
    n=0
    for delta,u,v,e in itertools.product(range(4),(0,1,401,1600,4300),(0,530,1501,3000,5100),E):
        x=max(0,u-1);y=max(0,v-1)
        times=[-e,0,37,500,1000,1000+e]
        shortest=min(max(0,min(a,b)-max(a-x,b-y))for a in times for b in [t+delta*1000 for t in times])
        need(shortest==force((0,u),(delta,v),e),'pair bound')
        n+=1
    # Exhaust all subsets of index spans for tiny records.
    for delays in itertools.product((401,2100,4100),repeat=4):
        events=list(zip((0,0,1,2),delays))
        edges=[(i,j,force(events[i],events[j],0))for i in range(4)for j in range(i+1,4)]
        best=0
        for used in itertools.product([False,True],repeat=len(edges)):
            batch=[v for x,v in zip(used,edges)if x]
            if all(a[1]<b[0]for a,b in zip(batch,batch[1:])):best=max(best,sum(k for _,_,k in batch))
        need(best==pairs(events,0)[-1],'ordered pairs')
        n+=1
    return n
if __name__=='__main__':
    args=sys.argv[1:]
    if args==['--verify']:
        data=verify(read(OUTPUT))
    else:
        need(len(args)==3 and args[0] in ['--build','--replay','--current'],'arguments')
        data=verify(generate(*map(Path,args[1:]),args[0]=='--current'))
        raw=encode(data)+b'\n'
        if args[0]=='--build':
            with OUTPUT.open('xb') as f:f.write(raw)
        if args[0]!='--current':need(OUTPUT.read_bytes()==raw,'archive replay')
    print('Numeric records only',tests(),data['api'])
