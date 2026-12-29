"""Decompose elapsed time without assigning overlapped time to a specific transfer."""
from pathlib import Path
from fractions import Fraction as F
from bisect import bisect_left
import sys,json,math,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan74 as p,review74 as a,parts74 as part
from plan74 import HERE,ROOT,NS,OPS,TARGET,N,need,hexof,enc
def ss(d):
    r=d['segment'];rows=r['rows'];m=d['samples'];left=r['start_ns'];right=r['end_ns']
    times=[row[7]-left for row in rows];span=right-left
    need(0<times[0]<=times[-1]<span and sorted(times)==times,'complete rows')
    total=len(rows);n_core=sum(row[10] for row in rows)
    def extent(lo,hi):
        i=bisect_left(times,lo);j=bisect_left(times,hi)
        need(i<j,'missing minute')
        u=rows[i:j]
        ev=sum(r[10] for r in u)
        t0=left+lo;t1=left+hi
        before=max(k for k,q in enumerate(m) if q['e1_ns']<=t0)
        after=min(k for k,q in enumerate(m) if q['e0_ns']>=t1)
        inner=[x for x in m if t0<=x['e0_ns'] and x['e1_ns']<=t1]
        need(len(inner)>=2,'samples')
        lower=inner[-1]['delta_mJ']-inner[0]['delta_mJ']
        upper=m[after]['delta_mJ']-m[before]['delta_mJ']
        need(0<=lower<=upper,'energy interval')
        power=[lower*10**12//(hi-lo),-(-(upper*10**12)//(hi-lo))]
        return dict(start_ns=lo,end_ns=hi,first=i,jobs=j-i,events=ev,TOPS=a.rate(j-i,hi-lo),
            kernel_TOPS=a.rate(j-i,ev),uW=power,observations=len(inner),
            temp_C=[min(q['C'] for q in inner),max(q['C'] for q in inner)],flag4=sum(bool(q['flags']&4) for q in inner))
    minutes=[extent(i*60*NS,(i+1)*60*NS) for i in range(30)]
    completed=sum(z['jobs'] for z in minutes)
    tail=total-completed
    need(completed==bisect_left(times,1800*NS) and
        sum(z['events'] for z in minutes)+sum(row[10] for row in rows[completed:])==n_core,'partition')
    prior=json.loads(p.pin(ROOT/'r66/ceilings.json','cabb2ab29a9b592f65e8f227bd72053d64c7c1037db51b952fafc637757be0ed'))['calculated']
    def per(t,c,n):
        return dict(wall_ns=t,kernel_ns=c,count=n,wall_TOPS=a.rate(n,t),event_TOPS=a.rate(n,c),
            mean_elapsed_ns=t/n,mean_event_ns=c/n,difference_ns=(t-c)/n,outside=(t-c)/t)
    old=per(prior['elapsed_ns'],prior['event_ns'],prior['shots'])
    new=per(span,n_core,total)
    gap=F(old['wall_ns']-old['kernel_ns'],old['count'])-F(span-n_core,total)
    k=F(n_core,total)-F(old['kernel_ns'],old['count'])
    need(gap-k==F(old['wall_ns'],old['count'])-F(span,total),'accounting')
    minimum=min(row[10] for row in rows)
    # With non-overlapping compute and all other time set to zero, repeat the minimum observed event.
    solver=dict(fastest_ns=minimum,fastest_TOPS=a.rate(1,minimum),
       observed_full_gain=float(F(old['wall_ns']*total,old['count']*span)-1),
       required_speed_ratio=float(F(TARGET*1000*span,OPS*total)),
       event_ratio=float(F(TARGET*1000*n_core,OPS*total)),
       fastest_ratio=float(F(TARGET*1000*minimum,OPS)),
       required_max_ns=float(F(OPS,TARGET*1000)),event_change_ns=float(k),uncovered_drop_ns=float(gap),
       elapsed_drop_ns=float(gap-k))
    # Independent completeness rule that waits for the last job in each receipt page.
    deadlines=times[N-1::N]
    need(len(deadlines)*N==len(times),'full groups')
    deferred=[u for t in deadlines for u in [t]*N]
    windows=[a.window(deferred,span,t) for t in (1000,60000,1800000)]
    return dict(first=old,second=new,minutes=minutes,tail_jobs=tail,tail_ns=span-1800*NS,
        completed=completed,checked_word_count=total*p.W,accounting=solver,whole_frame_windows=windows)
def compute():
    key=json.loads((HERE/'catalog74.json').read_bytes())['duration']
    b=part.unpack(key,'duration')
    d=part.unpack_data(b)
    need(d['mode']=='duration' and d['complete'],'duration result')
    out=ss(d)
    score=json.loads((HERE/'analysis74.json').read_bytes())['duration']
    need(score['shots']==out['second']['count'] and score['source']==hexof(b) and score['ready']
       and score['completions_before_1800']==out['completed'],'receipt match')
    return dict(capture=hexof(b),**out)
if __name__=='__main__':
    out=compute()
    if len(sys.argv)==1:print(enc(out).decode())
    else:
        need(sys.argv[1:]==['--verify'] and enc(out)==(HERE/'intervals74.json').read_bytes().strip(),'comparison')
        print('Duration and paired time accounting',out['completed'],out['tail_jobs'])
