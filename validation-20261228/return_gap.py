"""Bound gaps and returns between adjacent historical R74 compute events.
No driver, configuration changes or newly measured speed. All solver times in ps.
"""
from pathlib import Path
import sys,json
HERE=Path(__file__).resolve().parent
PUB=HERE if (HERE/'event_floor.py').is_file()else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(PUB)]
import event_floor as archive,rot_signal as signal
from stream_protocol import encode,read,need,sha,NS,OPS,WORDS
RATES=(0,1,5,10)
PAD=2000000
ORDERS=('retry','standby','regular','between')
FLOOR=10000000000
def natural(k):return type(k)is int and 0<=k<2**53
def calls(d):
    """Join the pre-submit checkpoint of each shot to one or two paired queries."""
    rows=d['segment']['rows'];samples=d['samples'];cp=d['checkpoints']
    need(len(cp)==len(rows)+16 and len(d['paired_queries'])==len(samples)+len(d['rechecks']),'length')
    seen=attempt=extra=0;last=-NS;floor=0;previous=3
    out=[]
    for pos,(start,ix) in enumerate(cp):
        forced=pos<13 or pos>=13+len(rows)
        sample=forced or start-last>=205000000
        need(natural(start) and floor<=start and type(ix)is int and ix==(seen if sample else -1),'sampling rule')
        cls='between';stop=start
        if sample:
            s=samples[seen];seen+=1;last=start;stop=s['sample_ns']
            need(s['start_ns']==start<stop<=d['end_ns'] and s['compute']<.5 and s['external']<35,'monitor')
            bad=s['retry_bad'];cls='regular'
            spans=[(start,s['e0_ns'],0)]
            if bad:
                j,delay,x,l,r=d['rechecks'][extra];extra+=1
                need(j==ix and x==bad and 0<=delay<350000000 and start==l['census0_ns'] and
                     l['power1_ns']+delay<=r['census0_ns']<=r['census1_ns']<=s['e0_ns'],'retry time')
                spans=[(l['census1_ns'],l['power0_ns'],x),(l['power1_ns']+88000000,r['census0_ns'],0)]
                cls='retry'
            for left,right,count in spans:
                q=d['paired_queries'][attempt];attempt+=1
                j,mask,a,b,c,h,p,r,total,faults=q
                need(all(map(natural,q))and j==ix and left<=a<=b<=c<=h<=right and h-a<250000000 and
                  mask==int(p>0)+2*int(r>0) and (previous==3 or mask==3)and previous&mask and
                  max(p,r)<=total<=p+r and faults==count<=total,'pair')
                previous=mask
                if not p:
                    need(c-b>=90000000 and not bad,'alternate path')
                    cls='standby'
        if not forced:
            i=pos-13;left=rows[i-1][3]if i else d['segment']['boot_ns']
            need(left<=start<=stop<=rows[i][0]and (i<3 or stop<=rows[i-3][5]),'relative placement')
            out.append((cls,start*1000,stop*1000))
        floor=stop
    need((seen,attempt,extra)==(len(samples),len(d['paired_queries']),len(d['rechecks'])),'all samples')
    return out
def graph(low,high):
    """Maximum lower bound x[v]-x[u] on the six-event ring.
    Every nontrivial simple path goes one way round the ring.
    """
    p=[0];q=[0]
    for a,b in zip(low[:5]+[-high[5]],[-x for x in high[:5]]+[low[5]],strict=True):
        need(a+b<=0,'range')
        p.append(p[-1]+a);q.append(q[-1]+b)
    need(p[-1]<=0 and q[-1]<=0,'impossible cycle')
    return [[max(p[j]-p[i]+(p[6]if j<i else 0),q[i]-q[j]+(q[6]if i<j else 0))
           for j in range(6)]for i in range(6)]
def ring(times,r,pad):
    return graph([max(0,(1000-r)*v-pad)for v in times],[(1000+r)*v+pad for v in times])
def advance(d,start,after,prev):
    a=max(start,prev[0]);b=prev[1];c=max(after,prev[2])
    return tuple(max(a+x,b+y,c+z)for x,y,z in zip(d[0],d[2],d[4]))
def back(d,stop,nxt):
    x,y,z=nxt;z=min(stop,z)
    return tuple(min(x-v[1],y-v[3],z-v[5])for v in d)
def local(g,e,l,i,j):
    return max(g[i][j],e[j]-l[i]),min(-g[j][i],l[j]-e[i])
def distance(g,h,e,l,u,v,i,j):
    # First row i to second row j. A path either visits the time origin
    # or uses exactly one of the three stream-order edges.
    return (max(u[j]-l[i],g[i][1]+h[0][j],g[i][3]+h[2][j],g[i][5]+h[4][j]),v[j]-e[i])
def pair(g,h,e,l,u,v):
    gap=distance(g,h,e,l,u,v,3,2)
    end=distance(g,h,e,l,u,v,5,2)
    cross=distance(g,h,e,l,u,v,4,3)
    read=local(g,e,l,4,5);main=local(h,u,v,2,3)
    intersection=[max(0,min(a,b,c,-x))for a,b,c,x in zip(read,main,cross,end[::-1])]
    need(all(0<=a<=b for a,b in (gap,read,main,intersection)),'invalid endpoints')
    return gap,intersection
def timeline(rows,r,pad=PAD):
    front=[];prev=[0]*3
    for i,row in enumerate(rows):
        g=ring(row[8:14],r,pad)
        after=rows[i+1][2]if i+1<len(rows)else row[3]
        e=advance(g,row[1]*1000,after*1000,prev)
        need(e[5]<=1000*row[5],'host deadline')
        prev=e[1::2];front.append(e)
    nxt=[2**53]*3;future=None
    for i in range(len(rows)-1,-1,-1):
        row=rows[i];g=ring(row[8:14],r,pad)
        e=front[i];l=back(g,1000*row[5],nxt)
        need(all(0<=x<=y<2**53 for x,y in zip(e,l)),'empty time interval')
        if future:
            h,u,v=future
            gap,cross=pair(g,h,e,l,u,v)
            yield i+1,e[3],l[3],gap,cross
        future=g,e,l;nxt=l[::2]
def stats(rows,info,r):
    groups={k:dict(n=0,min_gap=None,max_gap=0,sum_gap=[0,0],positive=0,large=[0,0],
                 overlap=[0,0],sum_overlap=[0,0],in_check=[0,0])for k in ORDERS}
    committed=0
    low=lambda t:max(0,(1000-r)*t-PAD)
    high=lambda t:(1000+r)*t+PAD
    for j,early,late,gap,over in timeline(rows,r):
        old=rows[j-1]
        need(high(old[11])+high(old[12])<=gap[0]+low(rows[j][10]),'return could reach later kernels')
        committed+=min(gap[0],low(old[11]))
        kind,a,b=info[j];q=groups[kind]
        q['n']+=1
        q['min_gap']=gap[0]if q['min_gap']is None else min(q['min_gap'],gap[0])
        q['max_gap']=max(q['max_gap'],gap[1])
        q['positive']+=int(gap[0]>0)
        for k,y in enumerate((late,early)):
            q['sum_gap'][k]+=gap[k]
            q['large'][k]+=int(gap[k]>=FLOOR)
            q['in_check'][k]+=max(0,b-max(a,y))
            q['overlap'][k]+=int(over[k]>0)
            q['sum_overlap'][k]+=over[k]
    return groups,committed
def bounds(seg,info,r):
    rows=seg['rows']
    groups,excluded=stats(rows,info,r)
    lower=lambda q:max(0,(1000-r)*q-PAD)
    runtime=(seg['end_ns']-seg['start_ns'])*1000
    first=(rows[0][1]-seg['start_ns'])*1000+sum(map(lower,rows[0][8:10]))
    last=(seg['end_ns']-rows[-1][5])*1000+sum(map(lower,rows[-1][11:13]))
    gpu=sum(lower(q[10])for q in rows)
    return_min=sum(lower(q[12])for q in rows[:-1])
    free=runtime-first-last-gpu-excluded
    need(free>=0 and return_min>0,'total gap budget')
    return dict(groups=groups,head_ps=first,tail_ps=last,compute_min_ps=gpu,return_min_ps=return_min,
           reserved_ps=excluded,uncovered_max_ps=free,overlap_min_ps=max(0,return_min-free),
           fraction_ppm_floor=max(0,return_min-free)*1000000//return_min)
def summary(d,mode):
    archive.stream(d,2048 if mode=='pilot'else 58944)
    need(d['mode']==mode and d['tag']=='late','R74')
    s=d['segment'];rows=s['rows']
    n=len(rows)
    for i,v in enumerate(rows):
        need(all(natural(x)for x in v)and all(signal.compatible(x)for x in v[8:])and
             s['boot_ns']<=v[0]<v[1]<=v[2]<=v[3]<=v[5]<=v[6]<=v[7]<=s['drain_ns'] and
             v[2]<=v[4]<=v[5]and (rows[i+1][2]<=v[4]<=rows[i+1][3]if i+1<n else v[3]<=v[4]),'host order')
    info=calls(d)
    special=[i for i in range(1,n)if info[i][0] in ORDERS[:2]]
    post=[i for i in range(1,n)if rows[i-1][11]>=FLOOR//1000]
    need(special==post and all(12<=j<n-12 for j in special)and all(y-x>24 for x,y in zip(special,special[1:])),'match')
    need(info[0][0]not in ORDERS[:2],'initial')
    envelope={str(r):bounds(s,info,r)for r in RATES}
    durations=[(s[2]-s[1])//1000 for s in info]
    normal=[durations[i]for i in range(1,n)if info[i][0]not in ORDERS[:2]]
    neighbors={}
    for k in range(-12,13):
        values=[rows[i+k][10]for i in special]
        neighbors[str(k)]=dict(total_ns=sum(values),min_ns=min(values),max_ns=max(values),
             faster=sum(rows[i][10]<v for i,v in zip(special,values)))
    indices=set(special)
    count=len(special)
    total=s['end_ns']-s['start_ns']
    return dict(schema='ordered-return-1',mode=mode,n=n,duration_ns=total,checkpoints=len(d['checkpoints']),
        samples=len(d['samples']),paired=len(d['paired_queries']),rechecks=len(d['rechecks']),
        retries_with_16=sum(x[2]==16 for x in d['rechecks']),special=count,adjacent=n-1,
        compute_ns=sum(x[10]for x in rows),return_ns=sum(x[12]for x in rows[:-1]),
        post_event_ns=[max(rows[i-1][11]for i in range(1,n)if i not in indices),min(rows[i-1][11]for i in special)],
        checks_ns=[max(normal),min(durations[i]for i in special),max(durations[i]for i in special),
           sum(durations[i]for i in special)],envelope=envelope,neighbors=neighbors,
        next_milli=count*OPS//neighbors['0']['total_ns'],qualification=None)
def compute(root):
    a=archive.Archive(root)
    return {k:summary(a.join(74,k),k)for k in ('pilot','duration')}
if __name__=='__main__':
    q=compute(Path(sys.argv[1]))
    file=HERE/'return_gap.json'
    if sys.argv[2:]==['--freeze']:
        with file.open('xb')as f:f.write(encode(q))
    need(file.read_bytes()==encode(q),'time envelopes')
    for mode,z in q.items():
        print(mode,z['special'],z['next_milli'])
        for r,w in z['envelope'].items():print(r,[v['large'] for v in w['groups'].values()],w['fraction_ppm_floor'])
