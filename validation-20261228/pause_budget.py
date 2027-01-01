"""Count a millisecond at most once in a deliberately favorable PRL delay budget.
A hypothetical allocation of downtime, not a measurement of mining idle time.
"""
from pathlib import Path
from bisect import bisect_right,bisect_left
from heapq import heappush,heappop
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import receipt_resolution as rr,submission_windows as sw,prl_headroom as h,job_coverage as jc
from stream_protocol import encode,need,number
DAY=86400
STOP=DAY*1000
RATE=400*10**9
E=1
TESTS=sw.TRIALS

def merge(span,windows):
    need(number(span) and span>0,'extent')
    merged=[]
    for l,r in sorted(windows):
        need(type(l)is type(r)is int and l<=r,'interval')
        l=max(0,l);r=min(span,r)
        if l>=r:continue
        if merged and l<=merged[-1][1]:merged[-1]=(merged[-1][0],max(r,merged[-1][1]))
        else:merged.append((l,r))
    return merged

def free(span,used):
    last=0
    for l,r in used:
        if last<l:yield last,l
        last=r
    if last<span:yield last,span

def allocate(span,blocked,loads):
    """Consume free milliseconds in time order. At each moment, admit the
    live delay with the earliest deadline. Preemption is expressly allowed.
    """
    merged=merge(span,blocked)
    need(all(type(x)is type(y)is int and x<=y and number(n) for x,y,n in loads),'delay')
    todo=sorted(loads,reverse=True)
    heap=[];paid=0
    for s,end in free(span,merged):
        while s<end:
            while todo and todo[-1][0]<=s:
                _,stop,c=todo.pop()
                if stop>s and c:heappush(heap,(stop,c))
            while heap and heap[0][0]<=s:heappop(heap)
            if not heap:
                if not todo:break
                s=todo[-1][0];continue
            stop,need_ms=heappop(heap)
            cap=min(end,stop,todo[-1][0] if todo else end)
            take=min(need_ms,cap-s)
            need(take>0,'progress')
            s+=take;paid+=take
            if take<need_ms and s<stop:heappush(heap,(stop,need_ms-take))
    fixed=sum(r-l for l,r in merged)
    need(fixed+paid<=span,'capacity')
    return [fixed,paid]

def limits(jobs,replies,e,span=DAY):
    need(all(number(t) and 0<t<=span for t in jobs) and sorted(jobs)==jobs and
        all(number(t) and 0<t<=span and number(ms) for t,ms in replies) and number(e),'journal')
    low=sorted((t-e)*1000-ms for t,ms in replies)
    out=[]
    for left,right in zip([0,*jobs],[*jobs,span]):
        i=bisect_left(low,1000*(left+1))
        cap=right*1000
        if i<len(low):cap=min(cap,low[i]+(1+2*e)*1000)
        if cap>left*1000:out.append((1000*left,cap))
    return out

def front(log,x):
    y=x+DAY
    base=dict(day=h.numeric(log.interval(x,y)),**h.collect(log.parts,x,y))
    jobs=sorted(j-x for v in log.parts for j in v['jobs'] if x<j<=y)
    earned=sw.supports(log,x,y)
    q=dict(confirmed=len(earned),pair=sw.paired(log,x,y),
        bounds={str(e):sw.cap(jobs,earned,DAY,e)for e in sw.TESTS})
    budget=sw.figures(q,base)[str(E)]
    paid=sum(base['outcomes'][:2])*rr.WORK
    previous=jc.cost(base);ms=(previous-paid)//RATE
    need(paid+ms*RATE==previous,'millisecond units')
    ranges=limits(jobs,earned,E)
    actual=[];fixed=[];delay=[]
    for proc in log.parts:
        for a,b in zip(proc['reports'],proc['reports'][1:]):
            if b[1]is not None:actual.append((1000*(a[0]-x),1000*(b[0]-x)))
        for t,k,d,_ in proc['outcomes']:
            if not x<t<=y:continue
            s=t-x
            if k in ('error','closed'):
                i=bisect_right(jobs,s);end=jobs[i] if i<len(jobs) else DAY
                fixed.append((s*1000,(end+1)*1000))
            else:
                need(k in ('ok','stale','invalid') and number(d),'event')
                delay.append(((s-E)*1000-d,(s+1+E)*1000,d))
    gaps=list(free(STOP,merge(STOP,actual)))
    gap=sum(r-l for l,r in gaps)
    need(gap==1000*(base['day'][6]+base['day'][7]) and
         gap+sum(r-l for l,r in fixed)+sum(d for _,_,d in delay)==ms,'prior baseline')
    regular=fixed+gaps
    def credit(t):
        add=[] if t is None else [(s,min(r,s+1000+t))for s,r in ranges]
        return allocate(STOP,regular+add,delay)
    noextra=credit(None)
    def enough(t):return paid+sum(credit(t))*RATE>=STOP*RATE
    # Adding an allowed millisecond can remove at most one scheduled delay millisecond.
    l=-1;r=63001
    while l+1<r:
        t=(l+r)//2
        if enough(t):r=t
        else:l=t
    need(0<r<=63000 and not enough(r-1) and enough(r),'crossing')
    trials=[]
    for j,t in enumerate(TESTS):
        old_ms=ms+jc.union_ms(q['bounds'][str(E)]['curve'],t+1000)
        lower=credit(t)
        need(sum(noextra)<=sum(lower)<=old_ms and
             abs((paid+old_ms*RATE)/(DAY*10**12)-budget['rates'][j])<1e-9,'credit')
        trials.append([t,old_ms,*lower])
    need(sum(noextra)<=ms and r>=budget['required_ms'],'earlier rules')
    return dict(confirmed=len(earned),other=base['outcomes'][1],jobs=len(jobs),errors=len(fixed),
        missing_ms=gap,restart_ms=base['restart_credit_s']*1000,reply_ms=base['ok_ms']+base['other_ms'],
        pair=q['pair'],original_ms=ms,distinct_ms=noextra,tests=trials,
        old_threshold_ms=budget['required_ms'],threshold_ms=r,boundary=[sum(credit(r-1)),sum(credit(r))])

def build(root):
    log,begin=rr.source(root)
    rows=[front(log,begin+i*DAY)for i in range(3)]
    return dict(schema='pause-relaxation-1',timing_error_s=E,receipt=str(rr.WORK),per_ms=RATE,day_s=DAY,
           rows=rows,pool=None)

if __name__=='__main__':
    r=build(Path(sys.argv[1]))
    dest=Path(__file__).with_name('pause_budget.json')
    b=encode(r)+b'\n'
    if sys.argv[2:]==['--write']:
        with dest.open('xb')as f:f.write(b)
    need(dest.read_bytes()==b,'evidence')
    for v in r['rows']:print(v['pair']['jobs'],v['original_ms'],v['distinct_ms'],v['old_threshold_ms'],v['threshold_ms'])
