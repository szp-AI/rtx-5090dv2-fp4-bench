"""All feasible real offsets for integer time endpoints and fixed work per warp.

A count has to land in a positive overlap. No bandwidth or issue-rate assumption.
Jobs of identical duration AND origin are compressed. Exposure is reported only
when the entire offset set has been classified within the supplied search limit.
"""
from collections import Counter
from heapq import heappush, heappop
from itertools import accumulate
from bisect import bisect_right

def require(test,why):
    if not test:raise ValueError(why)

def integer(x):
    return type(x) is int and abs(x)<2**48

def offsets(parts,edges,amounts,unit,limit=8191):
    require(integer(unit) and unit>0 and integer(limit) and limit>0,'unit or limit')
    require(parts and all(integer(a) and integer(b) and a<b for a,b in parts),'jobs')
    require(len(edges)==1+len(amounts)>1 and all(map(integer,edges))
            and all(a<b for a,b in zip(edges,edges[1:])),'axis')
    total=unit*len(parts)
    require(total<2**52 and all(integer(n) and n>=0 for n in amounts) and sum(amounts)==total,'mass')
    starts=sorted(a for a,b in parts)
    ends=sorted(b for a,b in parts)
    prefix=list(accumulate(amounts,initial=0))
    lo=max(x-ends[n//unit] for x,n in zip(edges,prefix) if n<total)
    hi=min(x-starts[(n-1)//unit] for x,n in zip(edges,prefix) if n)
    info=dict(prefix=[lo,hi],single_map=False,ranges=[],state='empty_prefix')
    if lo>=hi:return info
    jobs=sorted((s,e,n*unit) for (s,e),n in Counter(map(tuple,parts)).items())
    bins=[(a,b,m) for a,b,m in zip(edges,edges[1:],amounts) if m]
    budget=limit
    class OutOfBudget(Exception):pass

    def test(a,b,kind):
        # common: eligible at ALL positions in (a,b), equality OK in the limit.
        # possible: eligible SOMEWHERE in (a,b); this relaxed graph can be too large.
        # point: exact strict inequalities at a == b.
        nonlocal budget
        budget-=1
        if budget<0:raise OutOfBudget()
        common=kind=='common'
        add_s,add_e=(b,a) if common else (a,b)
        i=0
        heap=[]
        for x,y,demand in bins:
            # All inputs integral. A strict end bound is equivalent to y-1.
            cutoff=y-add_s-int(not common)
            while i<len(jobs) and jobs[i][0]<=cutoff:
                _,e,u=jobs[i]
                heappush(heap,(e,i,u))
                i+=1
            cutoff=x-add_e+int(not common)
            while demand:
                if not heap:return False
                e,k,u=heappop(heap)
                if e<cutoff:return False
                n=min(u,demand)
                demand-=n
                if u>n:heappush(heap,(e,k,u-n))
        require(i==len(jobs) and not heap,'conservation')
        return True

    def divide(a,b,initial=False):
        if test(a,b,'common'):
            if initial:info['single_map']=True
            return [[a,b]]
        # All breakpoints are integers. The incidence graph is constant here.
        if b-a==1 or not test(a,b,'possible'):return []
        m=(a+b)//2
        left=divide(a,m)
        right=divide(m,b)
        # A feasible midpoint has a witness with strictly positive overlap on
        # both sides. If both sides are feasible, still check the point itself.
        if left and right and left[-1][1]==right[0][0]==m and test(m,m,'point'):
            left[-1][1]=right[0][1]
            right=right[1:]
        return left+right
    try:spans=divide(lo,hi,True)
    except OutOfBudget:return dict(info,state='unresolved',ranges=None,single_map=False)
    require(all(lo<=a<b<=hi for a,b in spans) and
            all(a[1]<=b[0] for a,b in zip(spans,spans[1:])),'order')
    state='fixed' if info['single_map'] else 'empty' if not spans else (
        'variable' if spans==[[lo,hi]] else 'partial')
    return dict(info,ranges=spans,state=state)

def inside(ranges,d2):
    # d2 is twice a candidate offset. A shared boundary is always excluded.
    require(ranges is not None and integer(d2),'query')
    i=bisect_right(ranges,[d2//2,2**53])-1
    return i>=0 and 2*ranges[i][0]<d2<2*ranges[i][1]
