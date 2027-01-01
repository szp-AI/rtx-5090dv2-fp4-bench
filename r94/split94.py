"""Compare two fixed wall days and their two disjoint, equal-time ends.
Use local numeric projections only. The two days are not independent trials.
"""
from pathlib import Path
from collections import Counter
from bisect import bisect_left,bisect_right
from math import comb
import json,sys,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from project94 import need,integer,enc,sha,count_target,DAY,CUT,END,NS,WARM,SPAN,HERE

def mean(a,b):
    need(type(a) is type(b) is int and b>0,'ratio')
    return (2*a+b)//(2*b)
def rate(n,t):return mean(n*(1<<53),t*10**6)
def fields(d,items):need(set(d)==set(items.split()),'fields')
def checked(p):
    fields(p,'version start stop events report')
    a,b=p['start'],p['stop'];events=p['events'];headers=p['report']
    need(integer(a) and integer(b) and 0<=a<b and type(p['version']) is int and
         p['version']==(223 if a<CUT else 224) and headers,'process')
    time=[];yes=[0];bad=[0]
    for t,k,lag in events:
        need(integer(t) and a<=t<=b and (not time or t>=time[-1]) and integer(k) and k in range(4),'event')
        need((lag is None and k==3) or (integer(lag) and lag>=0 and k!=3),'latency')
        time.append(t);yes.append(yes[-1]+int(k==0));bad.append(bad[-1]+int(k==2))
    for i,row in enumerate(headers):
        n,t,d,x,y,c,fan,w,mem,sm,mv=row
        need(all(integer(z) and z>=0 for z in [n,t,x,y,c,fan,w,mem,sm,mv]) and
             (d is None or integer(d) and d>=0) and c<130 and fan<=100 and w<2000,'report')
        need(a<=t<=b and (not i or (0<t-headers[i-1][1]<=70 and n>=headers[i-1][0])),'order')
        need(bisect_left(time,t)<=n<=bisect_right(time,t) and yes[n]==x and bad[n]==y,'both counters at header')
    return [[t,k,lag,int(k==0 and j<headers[-1][0])] for j,(t,k,lag) in enumerate(events)]
def ranges(sessions,end):
    need(type(sessions) is list and len(sessions)>=2 and sessions[0]['start']==0 and sessions[0]['stop']==sessions[1]['start']==CUT,'handoff')
    events=[];parts=[];gaps=[];last=0
    for i,p in enumerate(sessions):
        ev=checked(p)
        if i==0:need(all(t<CUT for t,k,_,_ in ev) and p['report'][-1][1]<CUT,'handoff earlier')
        else:
            if i==1:need(all(t>CUT for t,k,_,_ in ev) and p['report'][0][1]>CUT,'handoff later')
            else:need(last<p['start'],'order of processes')
            if last<p['start']:gaps.append((last,p['start']))
        events.extend(r for r in ev if r[0]<=end)
        for x,y in zip(p['report'],p['report'][1:]):
            if y[2] is not None:parts.append((x[1],y[1],y))
        last=p['stop']
    header=sessions[-1]['report']
    need(last==header[-1][1]>end and header[-1][0]==len(sessions[-1]['events']) and
        sum(r[1]>end for p in sessions for r in p['report'])==1,'first later report')
    return events,parts,gaps
def latency(rows):
    vals=sorted(x[2] for x in rows if x[2] is not None and x[1]==0)
    return dict(n=len(vals),total=sum(vals),p50_p95_max_ms=[vals[(len(vals)*k+99)//100-1] for k in (50,95,100)] if vals else [])
def readings(chunks):
    fields=(2,5,7,8,9,10)
    return dict(seconds=sum(n for n,q in chunks),
        weighted=[sum(n*r[i] for n,r in chunks) for i in fields],
        ranges=[[min(q[i] for n,q in chunks),max(q[i] for n,q in chunks)] for i in fields] if chunks else [])
def window(data,a,b):
    events,parts,gaps=data
    s=b-a;need(s>0,'duration')
    raw=[r for r in events if a<r[0]<=b]
    counts=[sum(r[1]==k for r in raw) for k in range(4)]
    confirmed=sum(r[3] for r in raw)
    chunks=[(min(b,y)-max(a,x),q) for x,y,q in parts if a<y and b>x]
    display=readings(chunks)
    gap=sum(max(0,min(y,b)-max(x,a)) for x,y in gaps)
    other=s-gap-display['seconds']
    need(other>=0 and 0<=confirmed<=counts[0],'coverage')
    return dict(span=s,counts=counts,firm=confirmed,required=count_target(s),micro_THS=rate(confirmed,s),
        gap=gap,unpaired=other,display=display,latency=latency(raw))

def match(parts,length):
    def clips(origin):
        return [(max(x-origin,0),min(y-origin,length),q) for x,y,q in parts if x<origin+length and y>origin]
    heads=clips(0);tails=clips(DAY);common=[]
    old=new=0
    while old<len(heads) and new<len(tails):
        x,y,r=heads[old];l,u,t=tails[new]
        seconds=min(y,u)-max(x,l)
        if seconds>0:common.append((seconds,r,t))
        old+=int(y<=u);new+=int(u<=y)
    before=readings([(s,r) for s,r,_ in common]);after=readings([(s,t) for s,_,t in common])
    by_sign=[sum(n for n,x,y in common if (y[2]>x[2])-(y[2]<x[2])==sign) for sign in [-1,0,1]]
    need(sum(by_sign)==before['seconds']==after['seconds']<=length,'paired coverage')
    bins=Counter()
    for sec,x,y in common:bins[x[8],y[8]]+=sec
    return dict(before=before,after=after,delta_sign_s=by_sign,memory_pairs=[[i,j,bins[i,j]] for i,j in sorted(bins)])

def exact(left,right):
    """Conditional two-sided test, assuming independent Poisson counts
    with one common rate and equal exposures. Use integer tail sums."""
    m=min(left,right);n=left+right
    mass=1;term=1
    for j in range(1,m+1):
        term=term*(n-j+1)//j
        mass+=term
    numer=min(1<<n,2*mass)
    need(term==comb(n,m),'last term')
    return dict(total=n,smaller=m,numerator=str(numer),billionths=mean(numer*10**9,1<<n))
def compare(old,new,days):
    s=old['span'];need(new['span']==s,'equal exposure')
    diff=new['firm']-old['firm']
    return dict(extra=diff,difference_micro_THS=rate(diff,s),
        day_effect_micro_THS=rate(diff,DAY) if days else None,
        conditional=exact(old['firm'],new['firm']))
def shift(n,interval):
    # Scenario only. Keep the exact count while allowing a change in
    # elapsed duration equal to a small wall-clock correction.
    return [[k,rate(n,interval+k)] for k in (-10,-5,-2,0,2,5,10)]
def decompose(q):
    fields(q,'through_s sessions instruments')
    end=q['through_s'];ss=q['sessions']
    need(type(q['instruments']) is list and integer(end) and CUT<end<=END,'end')
    data=ranges(ss,end)
    d={'head':window(data,0,CUT)}
    if end>=DAY:
        d.update(shared=window(data,CUT,DAY),resumed=window(data,0,DAY))
        need(d['resumed']['firm']==d['head']['firm']+d['shared']['firm'],'first day')
    same_hours=None;partial=None;hourly=[];delta=None
    if end>DAY:
        width=end-DAY
        same_hours=match(data[1],width)
        d['tail']=window(data,DAY,end)
        partial=window(data,0,width)
        delta=compare(partial,d['tail'],end==END)
        for i in range(0,width,3600):
            u=min(i+3600,width)
            hourly.append([window(data,a+i,a+u) for a in (0,DAY)])
    if end==END:
        d['updated']=window(data,CUT,END)
        need(partial==d['head'] and d['updated']['firm']==d['shared']['firm']+d['tail']['firm']
           and d['updated']['firm']-d['resumed']['firm']==delta['extra'],'cancellation of common part')
    sensitivity={k:shift(v['firm'],v['span']) for k,v in d.items() if v['span']>=3600}
    return dict(end_s=end,windows=d,shared_s=DAY-CUT,paired_display=same_hours,hours=hourly,earlier_matched=partial,
        sensitivity=sensitivity,difference=delta,independent_settlement=None,manual_frequency_intervention=False,
        proof_of_improvement=False,seconds_per_day=DAY)
