"""Half-open marker intervals, including sharp sensitivity bounds. CPU only."""
from heapq import heappush,heappop,heapreplace
from itertools import groupby
def need(test,why):
    if not test:raise ValueError(why)
def windows(intervals,slots):
    """Keep the latest slots+1 finishes among intervals starting no later than this start."""
    need(type(slots) is int and slots>0 and intervals,'capacity')
    high=[];live=[];peak=0;at=None;stretch=0;area=0;earliest=None
    for a,b in sorted(intervals):
        need(type(a) is int and type(b) is int and 0<=a<b,'interval')
        while live and live[0]<=a:
            x=heappop(live)
            if len(live)>=slots:area+=(x-at)*(len(live)+1-slots)
            at=x
        if len(live)>slots:area+=(a-at)*(len(live)-slots)
        at=a;heappush(live,b);peak=max(peak,len(live))
        if len(live)>slots and earliest is None:earliest=a
        if len(high)<=slots:heappush(high,b)
        elif b>high[0]:heapreplace(high,b)
        if len(high)>slots:stretch=max(stretch,high[0]-a)
    while len(live)>slots:
        x=heappop(live);area+=(x-at)*(len(live)+1-slots);at=x
    need((peak>slots)==(stretch>0)==(area>0)==(earliest is not None),'excess measures')
    return [peak,stretch,area,earliest]
def flexibility(blocks,capacity):
    """Two separate release models. All slots for a block start at its earliest marker."""
    w=len(blocks[0]);n=capacity*w
    starts=sorted((min(s for s,e in z),max(e for s,e in z),[e for s,e in z]) for z in blocks)
    prior=[];worst=0;allowed=None;lead=0;fail=0;missing=0;peak=0
    for t,g in groupby(starts,key=lambda u:u[0]):
        prior=[v for v in prior if v[1]>t]+list(g)
        counts=[e>t for _,_,a in prior for e in a]
        used=sum(counts);peak=max(peak,used)
        need_count=len(counts)-n
        if need_count<=0:continue
        missing=max(missing,need_count)
        if used>n:
            fail+=1
            continue
        worst+=1
        retired=[(t-e,b-t) for _,b,ends in prior for e in ends if e<=t]
        # Need any need_count returns by t. Equal endpoints do not overlap.
        grace=sorted((x for x,y in retired),reverse=True)[need_count-1]
        advance=sorted(y for x,y in retired)[need_count-1]
        allowed=grace if allowed is None else min(allowed,grace)
        lead=max(lead,advance)
    return [peak,missing,worst+fail,fail,None if fail else allowed,None if fail else lead]
METRICS=('envelope','after_all_start','through_first_end','all','warp')
def describe(blocks,capacity):
    w=len(blocks[0])
    need(capacity>0 and w>0 and all(len(x)==w for x in blocks),'launch')
    vectors=[([a for a,b in r],[b for a,b in r]) for r in blocks]
    compact=[(min(a),max(a),min(b),max(b)) for a,b in vectors]
    need(all(a<=s<e<=b for a,s,e,b in compact),'common warp window')
    types=[windows([(z[i],z[j]) for z in compact],capacity) for i,j in [(0,3),(1,3),(0,2),(1,2)]]
    types.append(windows([v for r in blocks for v in r],capacity*w))
    flex=flexibility(blocks,capacity)
    need(types[0][0]*w>=flex[0]>=types[4][0]>=types[3][0]*w,'envelopes')
    need((types[0][0]>capacity)==(flex[1]>0)==(flex[2]>0),'slack')
    return types,flex
def total(samples):
    vals=[v for v in samples if v is not None]
    return min(vals,default=None)
def aggregate(groups):
    metrics={}
    for j,name in enumerate(METRICS):
        rows=[r[j] for r,t in groups]
        metrics[name]=dict(peak=max(t[0] for t in rows),groups_above=sum(t[1]>0 for t in rows),
           longest_ns=max(t[1] for t in rows),excess_slot_ns=sum(t[2] for t in rows),first_ns=total(t[3] for t in rows))
    f=[v for r,v in groups];fail=sum(t[3] for t in f)
    return dict(metrics=metrics,simultaneous_start=dict(peak=max(t[0] for t in f),
        missing=max(t[1] for t in f),pressure_starts=sum(t[2] for t in f),infeasible_starts=fail,
        latest_grace_ns=None if fail else total(t[4] for t in f),
        earliest_required_ns=None if fail else max(t[5] for t in f)))
