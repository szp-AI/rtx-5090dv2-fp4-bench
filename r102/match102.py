"""A single integer allocation valid for a whole open interval of time shifts."""
from itertools import accumulate
from bisect import bisect_right,bisect_left
from heapq import heappush,heappop
import hashlib,struct
def need(t,why):
    if not t:raise ValueError(why)
def count(x):return type(x) is int and x>=0
def digest(b):return hashlib.sha256(b).hexdigest()
def prefix(parts,edges,values,unit):
    """The coordinates share a rate. A segment [s,e] shifts onto the bin axis by d."""
    need(count(unit) and unit>0 and len(parts)>0 and len(edges)==1+len(values)>1,'shape')
    need(all(type(a) is type(b) is int and a<b for a,b in parts),'segments')
    need(all(type(k) is int for k in edges) and all(a<b for a,b in zip(edges,edges[1:])),'edges')
    need(all(count(v) for v in values) and sum(values)==unit*len(parts),'mass')
    start=sorted(a for a,b in parts)
    end=sorted(b for a,b in parts)
    lower=[];upper=[]
    for i,(x,n) in enumerate(zip(edges,accumulate(values,initial=0),strict=True)):
        # At most floor(n/unit) jobs can have ended. At least ceil(n/unit)
        # must have started. A single point carries no positive work.
        if n<unit*len(parts):lower.append((x-end[n//unit],i))
        if n:upper.append((x-start[(n-1)//unit],i))
    lo=max(k for k,i in lower);hi=min(k for k,i in upper)
    return dict(open_ns=[lo,hi],lower_edges=[i for k,i in lower if k==lo],
                upper_edges=[i for k,i in upper if k==hi])
def assign(parts,edges,values,unit,lo,hi):
    # For all lo < d < hi, an edge (bin, job) is safe when
    # bin_start <= end+lo and bin_end >= start+hi.
    need(type(lo) is type(hi) is int and lo<hi,'nonempty interval')
    jobs=sorted((s+hi,e+lo,j) for j,(s,e) in enumerate(parts))
    queue=[];out=[];j=0
    for i,v in enumerate(values):
        while j<len(jobs) and jobs[j][0]<=edges[i+1]:
            _,limit,k=jobs[j]
            heappush(queue,(limit,k,unit));j+=1
        while v:
            if not queue:return None
            finish,k,rem=heappop(queue)
            if finish<edges[i]:return None
            amount=min(v,rem)
            out.append((i,k,amount))
            v-=amount;rem-=amount
            if rem:heappush(queue,(finish,k,rem))
    if j!=len(parts) or queue:return None
    return out
def audit(parts,edges,values,unit,lo,hi,out):
    need(lo<hi and out and len(out)<=len(parts)+len(values)+2,'allocation length')
    a=[0]*len(parts);b=[0]*len(values);seen=set()
    buf=bytearray()
    for i,j,k in out:
        need(all(count(z) for z in (i,j,k)) and i<len(b) and j<len(a) and k>0 and
            (i,j) not in seen,'index')
        s,t=parts[j]
        need(edges[i]<=t+lo and edges[i+1]>=s+hi,'positive overlap')
        seen.add((i,j));a[j]+=k;b[i]+=k
        buf.extend(struct.pack('<III',i,j,k))
    need(a==[unit]*len(parts) and b==list(values),'assignment conservation')
    return dict(links=len(out),mass=sum(b),digest=digest(buf))
def fit(parts,edges,values,unit,records=None):
    data=prefix(parts,edges,values,unit)
    lo,hi=data['open_ns'];data['allocation']=None
    if lo>=hi:return data
    out=assign(parts,edges,values,unit,lo,hi)
    if out is not None:
        data['allocation']=audit(parts,edges,values,unit,lo,hi,out)
        if records is not None:records.append(out)
    return data
def anchored(parts,edges,values,unit,lo,hi,goals,credit,rate,pad=0):
    """Conservative progress over a prefix starting at the first true marker.
    pad allows the true endpoints to move apart from shifted readings.
    lo and hi refer to the zero-padding calculation.
    """
    need(lo<hi and count(pad) and credit>0 and rate>0,'prefix assumptions')
    start=sorted(a*rate for a,b in parts);end=sorted(b*rate for a,b in parts)
    need(start[0]==0 and edges[0]==0,'origins')
    # With padding, d is in (lo-pad,hi+pad), and the true first
    # marker may differ by another pad. Times here are in ns * rate.
    left=[(x-hi-2*pad)*rate for x in edges[:-1]]
    right=[(x-lo+2*pad)*rate for x in edges[1:]]
    sums=list(accumulate(values,initial=0))
    def minimum(t):
        return max(unit*bisect_right(end,t-2*pad*rate),sums[bisect_right(right,t)])
    def maximum(t):
        return min(unit*bisect_left(start,t+2*pad*rate),sums[bisect_left(left,t)])
    def descent(fn):
        n=sums[-1]
        while True:
            k=fn(n*credit)
            need(k<=n,'descending')
            if k==n:return n
            n=k
    ans=[[ns,minimum(ns*rate),maximum(ns*rate)] for ns in goals]
    need(all(0<=a<=b<=sums[-1] for n,a,b in ans),'inconsistent envelopes')
    lo_n=descent(minimum);hi_n=descent(maximum)
    need(lo_n<=hi_n,'prefix order')
    return dict(pad_ns=pad,windows=ans,units_at_threshold=[lo_n,hi_n])