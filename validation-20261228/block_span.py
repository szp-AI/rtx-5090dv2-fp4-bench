"""Exact minimum trimming to fit R75 block spans into the queried concurrency.
No claim of actual residency, preemption or recovered GPU time.
"""
from pathlib import Path
from collections import Counter,defaultdict
from itertools import product,combinations_with_replacement
from heapq import heappush,heappushpop
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import schedule_effect as origin,marker_order as marks
from stream_protocol import need,encode,sha

CUTS=[0,32,128,1024,16000,64000,81920,131072]
INF=10**15
def peak(parts):
    edges=Counter()
    for s,e in parts:
        need(s<e,'positive')
        edges[s]+=1;edges[e]-=1
    n=k=0
    for t in sorted(edges):
        n+=edges[t];k=max(n,k)
    need(n==0,'closed')
    return k

def sweep(box,warps,c):
    # A block has a nonempty common interval. Its hull thus equals the union.
    events=defaultdict(lambda:[0,0,0])
    for j,items in enumerate(([(x,y)for x,y,s,e in box],[(s,e)for x,y,s,e in box],warps)):
        for u,v in items:
            need(u<v,'nonempty interval')
            events[u][j]+=1;events[v][j]-=1
    h=b=w=stamp=0
    peak_h=peak_b=peak_w=0
    joint=Counter()
    for t in sorted(events):
        if h>c:joint[h,b,w]+=t-stamp
        dh,db,dw=events[t]
        h+=dh;b+=db;w+=dw
        need(b<=h<=w,'hull and core')
        peak_h=max(h,peak_h);peak_b=max(b,peak_b);peak_w=max(w,peak_w)
        stamp=t
    need(h==b==w==0,'tail')
    return (peak_h,peak_b,peak_w),joint

def longest(box,c):
    # Largest common intersection among c+1 hulls. For each start keep
    # the c+1 latest ends of boxes whose start has already been seen.
    keep=[];length=0
    for s,e,_,_ in sorted(box):
        if len(keep)<c+1:heappush(keep,e)
        else:heappushpop(keep,e)
        if len(keep)==c+1:length=max(length,keep[0]-s)
    return length

def radius(box,c):
    # Shortest intervals keeping each core, given per-endpoint limit p.
    def possible(p):return peak([(min(x+p,s),max(y-p,e)) for x,y,s,e in box])<=c
    lo=-1;hi=max(max(s-x,y-e) for x,y,s,e in box)
    need(possible(hi),'cores exceed the proposed concurrency')
    while lo+1<hi:
        m=(lo+hi)//2
        if possible(m):hi=m
        else:lo=m
    return hi

def assign(cost):
    n=len(cost)
    u=[0]*(n+1);v=u.copy();m=u.copy();prev=u.copy()
    for i in range(1,n+1):
        m[0]=i;j=0
        best=[10**22]*(n+1)
        visited=[False]*(n+1)
        while True:
            visited[j]=True;ii=m[j];add=10**22;to=-1
            for k in range(1,n+1):
                if visited[k]:continue
                val=cost[ii-1][k-1]-u[ii]-v[k]
                if val<best[k]:best[k]=val;prev[k]=j
                if best[k]<add:to=k;add=best[k]
            need(to>0,'augmentation')
            for k in range(n+1):
                if visited[k]:u[m[k]]+=add;v[k]-=add
                else:best[k]-=add
            j=to
            if not m[j]:break
        while j:
            pre=prev[j];m[j]=m[pre];j=pre
    pairs=[(p-1,i) for i,p in enumerate(m[1:])]
    s=sum(cost[x][y] for x,y in pairs)
    need(all(u[i+1]+v[j+1]<=z for i,row in enumerate(cost) for j,z in enumerate(row)) and
         sum(u[1:])+sum(v[1:])==s,'primal and dual')
    return s,pairs

def trim(box,c,pad):
    # Real edges represent consecutive intervals of the same lane.
    # Dummy endpoints force c paths. Each core has positive length.
    n=len(box)
    if c>=n:return 0
    mat=[[INF]*(n+c) for _ in range(n+c)]
    for i,(s,e,a,b) in enumerate(box):
        need(s<=a<b<=e,'core')
        for j,(x,y,v,w) in enumerate(box):
            if max(b,e-pad)<=min(v,x+pad):mat[i][j]=max(0,e-x)
        for j in range(n,n+c):mat[i][j]=mat[j][i]=0
    value,edges=assign(mat)
    need(value<INF,'no path cover')
    new=[[s,e] for s,e,_,_ in box]
    for i,j in edges:
        if i>=n or j>=n:continue
        s,e,a,b=box[i];x,y,v,w=box[j]
        if e>x:
            meet=max(b,e-pad,x)
            need(meet<=min(v,x+pad,e),'handoff')
            new[i][1]=meet;new[j][0]=meet
    need(all(s<=x<=a<b<=y<=e and max(x-s,e-y)<=pad for (s,e,a,b),(x,y) in zip(box,new)),
         'retained cores')
    need(peak(new)<=c and sum(e-s for s,e,_,_ in box)-sum(y-x for x,y in new)==value,'capacity and cost')
    return value

def local(group,c,width,side):
    box=[];warp=[]
    for g in group:
        s=[v[side] for v in g];e=[v[3-side] for v in g]
        box.append((min(s),max(e),max(s),min(e)))
        warp.extend(zip(s,e))
    peaks,hist=sweep(box,warp,c)
    if not hist:return peaks,hist,None
    area=sum((k-c)*v for (k,b,w),v in hist.items())
    bound=radius(box,c)
    floor=trim(box,c,10**10)
    capped=trim(box,c,bound)
    span=longest(box,c)
    need(area<=floor<=capped and 0<span<=2*bound,'sensitivity')
    return peaks,hist,[peaks[0],sum(hist.values()),area,span,floor,capped,bound]

def summarize(n,slow,peaks,hist,cases,c):
    ordered=sorted(cases)
    affected={q[0] for q in ordered}
    return dict(batches=n,cap=c,slow=len(slow),slow_with_conflict=len(slow&affected),
        affected=len(affected),panels=sum(peaks.values()),peaks=[[*p,v] for p,v in sorted(peaks.items())],
        simultaneous=[[*p,v] for p,v in sorted(hist.items())],cases=ordered,
        totals=[sum(x[k] for x in cases) for k in (2,3,5,6)],
        free=[sum(q[4]>2*pad for q in ordered) for pad in CUTS],
        keep_core=[sum(q[7]>pad for q in ordered) for pad in CUTS])

def replay(path):
    data,rev=origin.extract(path)
    need(len(data['rows'])==600 and data['complete'] and rev['source']==origin.SOURCE,'capture')
    out={}
    for tag in ('t2','t4','b2','b4'):
        width=int(tag[1]);c=data['probe_capacity']['paired'][str(width)]
        need(c*width==12,'query')
        fast=[Counter(),Counter()];tables=[Counter(),Counter()];cases=[[],[]]
        n=0;slow=set()
        for k,r in enumerate(data['rows'][24:],24):
            if r['tag']!=tag:continue
            n+=1
            need(r['warps']==width and r['phase']=='measure' and r['mode']==(2 if tag[0]=='t' else 3),'row')
            if r['wall_ns']>127000000:slow.add(k)
            roles,items=marks.records(r['markers'],width)
            by=defaultdict(list)
            for j,a in enumerate(roles):by[a].append(items[j*width:(j+1)*width])
            need(len(by)==170,'placement')
            for g in by.values():
                for side in (0,1):
                    p,h,v=local(g,c,width,side)
                    fast[side][p]+=1;tables[side].update(h)
                    if v:cases[side].append([k,*v])
        need(n==48,'runs')
        out[tag]={name:summarize(n,slow,fast[j],tables[j],cases[j],c)
                  for j,name in enumerate(('outer','inner'))}
    return dict(schema='block-spans-1',source=origin.SOURCE,cuts=CUTS,by_tag=out,
        columns='row peak elapsed area intersection trim capped radius'.split(),
        residency=None,device_runs_added=0,throughput=None)

def tiny():
    candidates=[(x,y,s,e) for x,s,e,y in combinations_with_replacement(range(5),4) if s<e]
    options={g:[(x,y,(x-g[0])+(g[1]-y),max(x-g[0],g[1]-y))
                for x in range(g[0],g[2]+1) for y in range(g[3],g[1]+1)] for g in candidates}
    tests=allocations=0
    for box in combinations_with_replacement(candidates,3):
        c=peak([(s,e)for x,y,s,e in box])
        if peak([(x,y)for x,y,s,e in box])<=c:continue
        choices=[]
        for v in product(*(options[g] for g in box)):
            allocations+=1
            if max(sum(a<=t<b for a,b,u,w in v) for t in range(4))<=c:
                choices.append((sum(x[2] for x in v),max(x[3] for x in v)))
        m=radius(box,c)
        need(m==min(r for s,r in choices) and min(choices)[0]==trim(box,c,10) and
             min(s for s,r in choices if r<=m)==trim(box,c,m),'exact clipping enumeration')
        tests+=1
    return tests,allocations

if __name__=='__main__':
    need(len(sys.argv)==3 and sys.argv[1] in ('--write','--verify'),'arguments')
    d=replay(sys.argv[2])
    dest=HERE/'block_span.json'
    b=encode(d)+b'\n'
    if sys.argv[1]=='--write':
        with dest.open('xb') as f:f.write(b)
    need(dest.read_bytes()==b,'replay')
    print('R75 block intervals',sha(b),tiny())
