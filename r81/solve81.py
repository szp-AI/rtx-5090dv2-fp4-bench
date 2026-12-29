"""Integer timing bounds for the existing six-event, three-stream evidence.
All clocks below are relative. A tick here is one ps, for exact arithmetic only.
"""
from hashlib import sha256
from struct import Struct
from collections import namedtuple
from itertools import accumulate
Row=namedtuple('Row','upload download done lo hi')
clock=Struct('<6q')
def need(c,s):
    if not c:raise ValueError(s)
def limits(d,g,pad):
    need(len(d)==6 and all(type(v) is int and 0<=v<10**9 for v in d),'durations')
    need(type(g) is int and 0<=g<=1000 and type(pad) is int and pad>=0,'tolerance')
    low=[max(0,v*(1000-g)-pad) for v in d]
    high=[v*(1000+g)+pad for v in d]
    return low,high
def make(rows,g,pad=2_000_000):
    out=[]
    for i,r in enumerate(rows):
        after=rows[i+1][2] if i+1<len(rows) else r[3]
        out.append(Row(r[1]*1000,after*1000,r[5]*1000,*limits(r[8:14],g,pad)))
    return out
def check_row(a,x):
    need(len(x)==6 and all(type(t) is int and 0<=t<2**53 for t in x),'time')
    need(x[0]>=a.upload and x[4]>=a.download and x[5]<=a.done,'host')
    for k in range(6):
        t=x[k+1]-x[k] if k<5 else x[5]-x[0]
        need(a.lo[k]<=t<=a.hi[k],'event')
def audit(seq,rows,left,right):
    need(len(seq)==len(rows)>0,'coverage')
    prev=[left]*6;h=sha256();active=0;outside=0;gaps=0
    for a,x in zip(rows,seq,strict=True):
        check_row(a,x)
        need(all(x[j]>=prev[j+1] for j in (0,2,4)),'stream reversal')
        active+=x[3]-x[2]
        outside+=x[2]-prev[3]
        gaps+=int(x[2]>prev[3])
        h.update(clock.pack(*x))
        prev=x
    need(prev[5]<=right,'last download')
    outside+=right-prev[3]
    need(active+outside==right-left,'partition')
    return dict(sha=h.hexdigest(),outside_ps=outside,interior=gaps-int(seq[0][2]>left))
def step(x,L,U):
    # Relax every directed edge in both directions until all six values stabilize.
    for _ in range(7):
        old=x.copy()
        for k in range(5):
            x[k+1]=max(x[k+1],x[k]+L[k])
            x[k]=max(x[k],x[k+1]-U[k])
        x[0]=max(x[0],x[5]-U[5])
        x[5]=max(x[5],x[0]+L[5])
        if x==old:return x
    raise ValueError('positive cycle')
def forward(a,prev,left):
    return [max(a.upload,prev[1]),left,prev[3],left,max(a.download,prev[5]),left]
def extremes(rows,left,right):
    earliest=[];latest=[];prev=[left]*6;nxt=[right]*6
    flip=lambda v:v[0:5][::-1]+[v[5]]
    for a in rows:
        prev=step(forward(a,prev,left),a.lo,a.hi)
        earliest.append(prev)
    for a in reversed(rows):
        # Reverse all times and edge directions. Upper deadlines become lower bounds.
        bases=[-min(nxt[4],a.done),-right,-nxt[2],-right,-nxt[0],-right]
        nxt=[-x for x in reversed(step(bases,flip(a.lo),flip(a.hi)))]
        latest.append(nxt)
    latest.reverse()
    need(all(all(x<=y for x,y in zip(a,b)) for a,b in zip(earliest,latest,strict=True)),'infeasible')
    return earliest,latest
def width(a):
    # The whole elapsed time can tighten an individual duration.
    low=max(a.lo[2],a.lo[5]-sum(a.hi[:5])+a.hi[2])
    high=min(a.hi[2],a.hi[5]-sum(a.lo[:5])+a.lo[2])
    need(0<=low<=high,'impossible duration')
    return low,high
def path_bound(early,late,caps,left,right):
    """Maximize the sum of non-overlapping certified deficits in linear time."""
    n=len(caps)
    start=[x[2] for x in early]+[right]
    stop=[left]+[x[3] for x in late]
    prefix=list(accumulate(caps,initial=0))
    # Window (i,k) skips the two anchors. Core times strictly between them
    # total at most prefix[k]-prefix[i+1]. Include virtual endpoints -1,n.
    score=[0];predecessor=[]
    carry=-left;origin=-1
    for k in range(n+1):
        proposal=carry+start[k]-prefix[k]
        predecessor.append(origin if proposal>score[-1] else None)
        score.append(max(score[-1],proposal))
        if k<n:
            other=score[-1]-stop[k+1]+prefix[k+1]
            if other>carry:carry,origin=other,k
    proof=[];k=n
    while k>=0:
        i=predecessor[k]
        if i is None:
            k-=1
            continue
        dt=start[k]-stop[i+1]
        extra=dt-(prefix[k]-prefix[i+1])
        need(extra>0 and i<k,'zero certificate')
        proof.append([i,k,extra]);k=i
    proof.reverse()
    need(all(a[1]<=b[0] for a,b in zip(proof,proof[1:])) and
         sum(v for _,_,v in proof)==score[-1],'overlap or value')
    return score[-1],proof
def construct(rows,late,bounds,left,large):
    # These are proposed matching assignments. Never infer attainability until
    # an independent check of every edge and the value of the objective.
    prev=[left]*6;seq=[]
    for a,b,(lo,hi) in zip(rows,late,bounds,strict=True):
        x=forward(a,prev,left)
        if large:
            first=step(x.copy(),a.lo,a.hi)
            x[3]=min(first[2]+hi,b[3])
            prev=step(x,a.lo,a.hi)
        else:
            L=a.lo.copy();U=a.hi.copy();L[2]=U[2]=lo
            prev=step(x,L,U)
        seq.append(prev)
    return seq
def solve(rows,left,right):
    need(rows and 0<=left<right<2**53,'span')
    early,late=extremes(rows,left,right)
    lo=audit(early,rows,left,right);hi=audit(late,rows,left,right)
    bounds=[width(a) for a in rows]
    caps=[q[1] for q in bounds]
    floor,proof=path_bound(early,late,caps,left,right)
    ceil=right-left-sum(q[0] for q in bounds)
    a=construct(rows,late,bounds,left,True)
    v=audit(a,rows,left,right)
    b=construct(rows,late,bounds,left,False)
    w=audit(b,rows,left,right)
    need(0<=floor==v['outside_ps']<=w['outside_ps']==ceil<=right-left,'unmatched bounds')
    for q in [lo,hi]:need(floor<=q['outside_ps']<=ceil,'reference schedule')
    return dict(first=lo,last=hi,minimum=v,maximum=w,path=proof),early,late,caps
