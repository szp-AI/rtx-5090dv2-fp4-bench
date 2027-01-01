"""Clock-step sensitivity. All arithmetic is on integer ticks and intervals are open on the left."""
from collections import Counter
def need(ok,why):
    if not ok:raise ValueError(why)
class StepMap:
    def __init__(self,steps,end):
        self.chunks=[];self.steps=steps
        left=0;shift=0
        for old,new in steps:
            need(type(old) is type(new) is int and 0<old<end and 0<new<end and left<=old,'time step')
            # Include both readings at a transition, widening the possible set if necessary.
            self.chunks.append((left,old,shift))
            shift+=old-new;left=new
        need(type(end) is int and end>left,'wall end')
        self.chunks.append((left,end,shift))
        self.wall=end;self.end=end+shift
        need(self.end==sum(b-a for a,b,_ in self.chunks),'total elapsed')
    def bounds(self,t,margin=0):
        need(type(t) is type(margin) is int and margin>=0,'tick values')
        left=t-margin;right=t+margin
        lo=hi=None
        for a,b,d in self.chunks:
            if left>b or right<a:continue
            x=max(left,a)+d;y=min(right,b)+d
            lo=x if lo is None else min(x,lo)
            hi=y if hi is None else max(y,hi)
        need(lo is not None and 0<=lo<=hi<=self.end,'no allowed timestamp')
        return (lo,hi)
    def fixed(self,t):
        a,b=self.bounds(t)
        need(a==b,'ambiguous anchor')
        return a
    def clock(self,t):
        values={t-d for a,b,d in self.chunks if a+d<=t<=b+d}
        need(len(values)==1,'ambiguous endpoint')
        return values.pop()
def counts(bounds,l,r):
    need(l<r,'window')
    low=high=0
    for a,b in bounds:
        need(0<=a<=b and b-a<r-l,'stamp width')
        low+=l<a and b<=r
        high+=l<b and a<=r
    return [low,high]
def sweep(bounds,start,end,width,possible):
    # Guaranteed for t in [latest,earliest+width). Possible for t in [earliest,latest+width).
    need(0<=start<=end and width>0,'support')
    changes=Counter({start:0,end+1:0})
    for a,b in bounds:
        need(0<=a<=b and b-a<width,'window shorter than uncertainty')
        lo,hi=(a,b+width) if possible else (b,a+width)
        x=max(start,lo);y=min(end+1,hi)
        if x<y:changes[x]+=1;changes[y]-=1
    active=0;peak=-1;ticks=0;last=start
    for at,delta in sorted(changes.items()):
        if at>last:
            if active>peak:peak=active;ticks=0
            if active==peak:ticks+=at-last
        active+=delta;last=at
        need(active>=0,'negative occupancy')
    need(active==0 and 0<ticks<=end-start+1,'sweep')
    return [peak,ticks]
def scan(bounds,start,end,width):
    low,high=[sweep(bounds,start,end,width,flag) for flag in (False,True)]
    need(low[0]<=high[0],'ordering')
    return dict(guaranteed=low,possible=high)
def shortest(bounds,goal):
    # Intervals give outer limits on possible timestamps. Use the goal-th largest right edge
    # of each prefix ordered by left edge. Add one tick for the open boundary.
    import heapq
    need(type(goal) is int and 1<=goal<=len(bounds),'receipt threshold')
    heap=[];answer=None
    for a,b in sorted(bounds):
        need(0<=a<=b,'receipt interval')
        if len(heap)<goal:heapq.heappush(heap,b)
        elif b>heap[0]:heapq.heapreplace(heap,b)
        if len(heap)==goal:
            width=max(1,a-heap[0]+1)
            if answer is None or width<answer:answer=width
    return answer
