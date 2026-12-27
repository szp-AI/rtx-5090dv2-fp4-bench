"""Bound progress on the same launch as each of four separately sampled counters."""
from pathlib import Path
from hashlib import sha256
from itertools import accumulate
from fractions import Fraction
from collections import Counter
import gzip,json,sys
base=Path(__file__).resolve().parent
fixed=dict(fp4='9c57a22cc2833e4156e29742d161eef3ee35165e86dcb235013fcb53ff3dda2b',
           int8='4ef93cb9f1e7763a136e4b0b5d43388d6e957b09714b9e873687b53d81fb6a0b',
           h16='60e7f7cd00ad30c9e42a75ec9297f4a1a74ac9651b5a396134184fb8ba24b4aa',
           h32='a6eacef1229f3f27968a88141b06829820300bfa59677d80a1a3e5f26cae4ffe')
order=('count','eligible','issue','pipe')
settings=[(32000,0),(32000,4000),(64000,0),(0,4000),(0,16000),(0,32000),(0,64000)]
windows=[('early',80000,350000),('late',1500000,None),('from1',1000000,None),
         ('from2',2000000,None),('middle',1500000,3500000)]
unit=8*2048
def need(b,msg):
    if not b:raise ValueError(msg)
def load(tag):
    raw=(base/(tag+'.json.gz')).read_bytes()
    need(sha256(raw).hexdigest()==fixed[tag],'transcript '+tag)
    data=json.loads(gzip.decompress(raw))
    need(set(data)==set(order) and [len(data[n]) for n in order]==[3,2,2,2],'group counts')
    return data
def check(v,g,metric):
    need(200<len(v)<512 and all(len(x)==4 and all(type(t) is int and 0<=t<2**32 for t in x)
        and 16000<=x[0]<=16033 and 0<x[1] and x[2]<=x[1] for x in v),'sample')
    need(len(g)==170 and g==sorted(g) and g[0][0]==0 and all(len(x)==129 and
         all(type(t) is int and 0<=t<500000 for t in x) and min(x[1:])>0 and
         sum(x)<500000 for x in g),'blocks')
    need(metric in order,'metric')
    if metric=='count':need(sum(x[3] for x in v)==unit*170*128,'execution count')
def onset(v):
    i=next(j for j,x in enumerate(v) if x[2]*100>=x[1]*99)
    t=sum(x[0] for x in v[:i])-sum(Fraction(x[0]*x[2],x[1]) for x in v[max(0,i-2):i])
    return round(t)
def segments(g):
    for x in g:
        y=list(accumulate(v*32 for v in x))
        yield from zip(y,y[1:])
def prefix_check(parts,edges,levels):
    """Necessary condition only. No offset fitted on other launches."""
    left=sorted(s for s,e in parts);right=sorted(e for s,e in parts)
    need(len(levels)==len(edges) and levels[0]==0 and levels[-1]==len(parts)*unit and
        all(x<=y for x,y in zip(levels,levels[1:])),'prefixes')
    lo=[];hi=[]
    for t,n in zip(edges,levels):
        a,r=divmod(n,unit)
        if a<len(right):lo.append(t-right[a])
        if n>0:hi.append(t-left[a-1+int(r>0)])
    return [max(lo),min(hi)]
def events_limit(steps,lower,upper,low):
    # Even positions are integer boundaries, odd ones represent open pieces.
    steps[lower]+=0
    values=list(accumulate(steps[t] for t in sorted(steps) if t<=upper))
    return (min if low else max)(values)
def envelope(parts,a,b,common,slack):
    """Minimum number certainly inside and maximum possibly touched.
    A marker s is mapped to s+d+e, |d|<=common shared, |e|<=slack per marker.
    Exact extrema of the two bounding counts over real d. Not an estimate
    of the actual distribution of work inside each marked segment.
    """
    need(a<b and common>=0 and slack>=0,'band arguments')
    lim=2*common
    full=Counter();touch=Counter()
    core=0
    earliest=a-common-slack;latest=b+common+slack
    always_left=a+common+slack;always_right=b-common-slack
    # Only the two event intervals are needed for each segment. In particular,
    # there is no uniform-rate assumption about segments touching an edge.
    for s,t in parts:
        if t<=earliest or s>=latest:continue
        if s>=always_left and t<=always_right:
            core+=1
            continue
        # [a+slack-s, b-slack-t] for containment, inclusive on both sides.
        l=max(-lim,2*(a+slack-s));r=min(lim,2*(b-slack-t))
        if l<=r:full[l]+=1;full[r+1]-=1
        # (a-slack-t, b+slack-s) for strictly positive overlap.
        l=max(-lim,2*(a-slack-t)+1);r=min(lim,2*(b+slack-s)-1)
        if l<=r:touch[l]+=1;touch[r+1]-=1
    lo=core+events_limit(full,-lim,lim,True);hi=core+events_limit(touch,-lim,lim,False)
    need(0<=lo<=hi<=len(parts),'counts')
    return [lo*unit,hi*unit]
def inspect(tag,metric,i,v,g):
    check(v,g,metric)
    origin=onset(v)
    edges=list(accumulate((r[0] for r in v),initial=-origin))
    parts=list(segments(g))
    mt=[a+b for a,b in zip(edges,edges[1:])]
    row=dict(tag=tag,metric=metric,rep=i,bins=len(v),origin=origin,periods=[])
    if metric=='count':
        prefix=list(accumulate((x[3] for x in v),initial=0))
        fit=prefix_check(parts,edges,prefix)
        need(-4000<=fit[0]<=fit[1]<=4000 and fit[0]<=0<=fit[1],'clock comparison')
        row['prefix']=fit
    for name,first,last in windows:
        indexes=[k for k,x in enumerate(mt) if 2*first<=x and (last is None or x<2*last)]
        need(indexes and indexes==list(range(indexes[0],indexes[-1]+1)),'continuous interval')
        left,right=edges[indexes[0]],edges[indexes[-1]+1]
        active=sum(v[k][2] for k in indexes);counter=sum(v[k][3] for k in indexes)
        need(active>0 and counter>0,'window denominator')
        limits=[envelope(parts,left,right,d,err) for d,err in settings]
        if metric=='count':need(all(a<=counter<=b for a,b in limits),'failed positive control')
        row['periods'].append(dict(edges=[left,right],n=len(indexes),active=active,counter=counter,limits=limits))
    return row
def result(rows):
    records=[]
    for tag in fixed:
        sub=[r for r in rows if r['tag']==tag]
        need(len(sub)==9,'cases')
        tests=[]
        for i,(d,e) in enumerate(settings):
            separate=[]
            for t in range(1,len(windows)):
                n=0
                for q in sub:
                    x=q['periods'][0];y=q['periods'][t]
                    n+=int(y['limits'][i][1]*x['active']<x['limits'][i][0]*y['active'])
                separate.append(n)
            tests.append(separate)
        records.append([tag,tests])
    return records
def run():
    rows=[]
    for tag in fixed:
        data=load(tag)
        for metric in order:
            for i,(v,g) in enumerate(data[metric]):rows.append(inspect(tag,metric,i,v,g))
    return dict(unit=unit,settings=settings,windows=windows,rows=rows,separated=result(rows),
        bins=sum(q['bins'] for q in rows),segments=len(rows)*170*128)
if __name__=='__main__':print(json.dumps(run(),separators=(',',':')))
