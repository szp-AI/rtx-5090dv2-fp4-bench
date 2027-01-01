"""Check two short local time series separate from share counting.
Instrument readings establish neither wall-outlet power nor a pool payment.
"""
from pathlib import Path
from collections import Counter
from bisect import bisect_left,bisect_right
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from project94 import need,integer,CUT,DAY,END,NS,WARM,SPAN
from split94 import fields,mean,rate,window,ranges

def driver(q):
    fields(q,'phase_ns seconds power status')
    phase=q['phase_ns'];secs=q['seconds'];rows=q['power']
    need(integer(phase) and -NS//2<=phase<=NS//2 and integer(secs) and 30<=secs<=SPAN,'schedule')
    need(type(rows) is list and rows,'power rows')
    lookup={}
    for i,r in enumerate(rows):
        need(type(r) is list and len(r)==16 and all(map(integer,r)),'instrument row')
        j,a,b,c,e,limit,enforced,avg,inst,usage,temp,u,core,mem,flags,wall=r
        need(-4<=j<=secs+4 and 0<a<=b<=c and 0<=e and limit==enforced==400000,'time and power limits')
        need(0<=temp<130 and 0<=u<=100 and all(0<x<2_000_000 for x in [avg,inst,usage,core,mem])
            and flags>=0,'instrument fields')
        if i:
            prev=rows[i-1]
            need(prev[0]<j and prev[3]<a and prev[4]<=e,'instrument order')
        lookup[j]=r
    need(rows[0][0]==-4 and rows[-1][0]==secs+4 and 0 in lookup and secs in lookup,'pre and post readings')
    core=[r for r in rows if 0<=r[0]<=secs]
    left,right=core[0],core[-1]
    origin=left[1]//NS
    need(all((origin+r[0])*NS<=r[1]<(origin+r[0]+1)*NS for r in rows),'scheduled interval')
    delta=[r[15]-(WARM+r[0])*NS for r in core]
    drift=[r[15]-phase-WARM*NS-r[3]+origin*NS for r in core]
    jump=[y[15]-x[15] for x,y in zip(core,core[1:])]
    spans=[right[1]-left[2],right[2]-left[1]]
    diff=right[4]-left[4]
    need(0<spans[0]<=spans[1] and diff>0,'counter interval')
    # Endpoint read times are bracketed by the start and return
    # timestamps of each call, in the same monotone host clock.
    interval=[diff*10**12//spans[1],(diff*10**12+spans[0]-1)//spans[0]]
    wall_cases=[]
    for x in (WARM,WARM+secs):
        changes=[i for i in range(1,len(rows)) if rows[i-1][-1]<=x*NS<rows[i][-1]]
        jumps=[i for i in range(1,len(rows)) if rows[i-1][-1]>x*NS>=rows[i][-1]]
        if len(changes)!=1 or jumps:break
        j=changes[0]
        if j+1>=len(rows):break
        wall_cases.append([rows[j-1][4],rows[j+1][4]])
    wall_bounds=None
    if len(wall_cases)==2:
        (a0,a1),(b0,b1)=wall_cases
        need(0<=a0<=a1<=b0<=b1,'cumulative readings across wall points')
        wall_bounds=[(b0-a1)*1000//secs,((b1-a0)*1000+secs-1)//secs]
    def stats(col):
        v=[r[col] for r in core]
        return [min(v),max(v),sum(v)]
    return dict(samples=len(core),lost=secs+1-len(core),limit_mW=400000,energy_mJ=diff,elapsed_ns=spans,
        monotone_micro_W=interval,wall_micro_W=wall_bounds,
        wall_step_ns=[min(jump),max(jump)],wall_backwards=sum(k<0 for k in jump),
        drift_ns=[min(drift),max(drift)],offset_ns=[delta[0],delta[-1]],phase_ns=phase,
        max_gap_ns=max(y[2]-x[1] for x,y in zip(core,core[1:])),
        max_read_ns=max(r[3]-r[1] for r in core),
        average_mW=stats(7),instant_mW=stats(8),temp=stats(10),util=stats(11),core=stats(12),mem=stats(13),
        average_over=sum(r[7]>400000 for r in core),instant_over=sum(r[8]>400000 for r in core),
        reasons=sorted(map(list,Counter(r[14] for r in core).items())))

def status(q,sessions,offset):
    rows=q['status'];secs=q['seconds']
    counts=Counter();lags=[];uptimes=[];rates=[];fees=[];mem=[];times=[]
    # A response is compatible with an integer time when the two
    # counters fit one common prefix in that second.
    marks=[]
    for p in sessions:
        hits=[t-offset for t,k,v in p['events'] if k==0]
        when=[t-offset for t,k,v in p['events'] if k in (0,2)]
        valid=[0]
        for t,k,v in p['events']:
            if k in (0,2):valid.append(valid[-1]+(k==0))
        marks.append((p['start']-offset,p['stop']-offset,hits,when,valid))
    need(type(rows) is list,'status list')
    for j,v in enumerate(rows):
        need(len(v)==17 and all(integer(k) for k in v[:4]),'status columns')
        n,t,d,ok,up,x,y,hps,fee,w,c,u,sm,memory,lat,online,last=v
        need(n>=0 and WARM*NS<t<=(WARM+secs)*NS and 0<=d<60*NS and ok in (0,1,2),'sample')
        need(not j or rows[j-1][0]<n and rows[j-1][1]<t,'status sequence')
        if not ok:
            need(all(x is None for x in v[4:]),'status failure')
            counts['failed']+=1;continue
        need(all(integer(x) and x>=0 for x in v[4:-1]) and (last is None or integer(last)) and
             0<=c<130 and 0<=u<=100 and online in (0,1),'status metrics')
        counts['read']+=1;counts['online']+=online;counts['reset']+=int(ok==2)
        rates.append(hps);fees.append(fee);mem.append(memory);times.append(d)
        lo=t//NS;hi=(t+d+NS//1000)//NS
        options=[r for r in marks if r[0]<=lo<=r[1]]
        if len(options)!=1:
            counts['unassigned']+=1;continue
        a,b,hits,when,num=options[0]
        uptimes.append(lo-a-up)
        which=x+y
        if which>=len(num) or num[which]!=x:counts['conflict']+=1
        elif bisect_left(when,lo)<=which<=bisect_right(when,lo):counts['same_s']+=1
        elif bisect_left(when,lo)<=which<=bisect_right(when,hi):counts['by_finish']+=1
        else:counts['conflict']+=1
        if x and x<=len(hits) and last is not None:lags.append(last-hits[x-1])
        else:counts['last_missing']+=1
    def bounds(v):return [min(v),max(v)] if v else None
    names='read online reset failed unassigned same_s by_finish conflict last_missing'.split()
    return dict(rows=len(rows),**{k:counts[k] for k in names},uptime_s=bounds(uptimes),latest_lag_s=bounds(lags),
        last_exact=sum(t==0 for t in lags),observed_fee_bp=bounds(fees),memory=bounds(mem),
        duration_ns=bounds(times),mean_hps=mean(sum(rates),len(rates)) if rates else None,rate_hps=bounds(rates))
def paired(q):
    inst=q['instruments']
    if not inst:return None
    need(len(inst)==2 and q['through_s']>DAY+WARM,'matched time')
    data=ranges(q['sessions'],q['through_s']);out=[]
    for i,m in enumerate(inst):
        offset=i*DAY
        length=min(SPAN,q['through_s']-offset-WARM)
        need(integer(m['seconds']) and m['seconds']==length,'observed length')
        out.append(dict(seconds=length,power=driver(m),local=status(m,q['sessions'],offset),
            production=window(data,offset+WARM,offset+WARM+length)))
    return dict(start_s=WARM,arms=out,matching_length=out[0]['seconds']==out[1]['seconds'],continuous_power_day=False)
