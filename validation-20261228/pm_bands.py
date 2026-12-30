"""Continuous duration bands and rank bounds for three recorded PM traces. CPU only."""
from pathlib import Path
from itertools import accumulate
from bisect import bisect_left
import sys, gzip, json, hashlib

HERE=Path(__file__).resolve().parent
REV='e8274861df1164f0cb7d6b137f9a363c33bb49e2'
PINS={
 'r55/fp4_bins.json.gz':'2bc53b3efac297ef0a18d775307b4e90c1e8e6a87712da0ce084be5c62bbb8d6',
 'r57/fp4.json.gz':'9c57a22cc2833e4156e29742d161eef3ee35165e86dcb235013fcb53ff3dda2b',
 'r102/alignment102.json':'78cfc65e2f53368a505307d5430555a38fb9ac35f4dabbe07a8cb689ea95d4cc'
}
H=3352000  # logical operations per nanosecond
W=32768    # logical operations per counted tensor instruction
TESTS=(900000,1000000,1001000)
def need(v,msg):
    if not v:
        raise ValueError(msg)

def read(folder,name):
    path=Path(folder)/name
    need(path.is_file() and not path.is_symlink(),'source')
    raw=path.read_bytes()
    need(hashlib.sha256(raw).hexdigest()==PINS[name],'digest')
    return json.loads(gzip.decompress(raw) if name.endswith('.gz') else raw)

def traces(folder):
    source=read(folder,'r55/fp4_bins.json.gz')
    peer=read(folder,'r57/fp4.json.gz')['count']
    ref=read(folder,'r102/alignment102.json')
    need(len(source)==len(peer)==3 and ref['pm_time_model'] and not ref['device_run'],'scope')
    for i,s in enumerate(source):
        need(s==[[d,t]for d,e,a,t in peer[i][0]],'PM counts')
        need(ref['rows'][i]['kind']=='fp4' and ref['rows'][i]['index']==i and
             len(s)==ref['rows'][i]['bins'] and sum(x[1]for x in s)==356515840,'same issue count')
    return source,ref

def prefix(grid):
    need(grid and all(type(t)is int and type(k)is int and t>0 and k>=0 for t,k in grid),'samples')
    t=[0]+list(accumulate(v[0]for v in grid))
    n=[0]+list(accumulate(v[1]for v in grid))
    live=[i for i,x in enumerate(grid) if x[1]]
    need(live,'empty trace')
    return t,n,live

def union(intervals):
    # Each input list uses a common lower end convention and a closed upper end.
    # For intervals meeting at x the one on the left includes x.
    out=[]
    for lo,hi in sorted(intervals):
        if not out or lo>out[-1][1]:
            out.append([lo,hi])
        else:
            out[-1][1]=max(out[-1][1],hi)
    return out

def bands(grid,free,outer,w=W,h=H):
    t,n,live=prefix(grid)
    ranges=[]
    for i in live if free else live[:1]:
        for j in live:
            if j<i:
                continue
            # Scaled nanoseconds. A positive intersection with both bins is
            # enough for the outer bound. A full pair is sufficient on the inside.
            left=max(0,t[j]-t[i+1]) if outer else t[j+1]-t[i]
            lo=h*left
            hi=min((n[j+1]-n[i])*w,t[-1]*h)
            if free is False:
                # Allow the latest possible origin as well for guaranteed
                # coverage within the retained trace. Never binds in the data.
                need((n[j+1]-n[i])*w < (t[-1]-t[i+1])*h,'retained support')
            if hi>lo or (not outer and hi==lo):
                ranges.append((lo,hi))
    return union(ranges)

def ranks(grid,d,w=W,h=H):
    t,n,live=prefix(grid)
    required=(d*h+w-1)//w
    spans=[]
    for i in live:
        j=bisect_left(n,n[i]+required)-1
        if j>=len(grid):
            break
        spans.append([i,j,max(0,t[j]-t[i+1]),t[j+1]-t[i],n[j]-n[i],n[j+1]-n[i]])
    f=live[0]
    complete=sum(value for j,(_,value) in enumerate(grid) if t[j+1]<=t[f]+d)
    touched=sum(value for j,(_,value) in enumerate(grid) if t[j]<t[f+1]+d)
    target=[s for s in spans if s[2]<d]
    free=max(n[j+1]-n[i] for i in live for j in live if i<=j and t[j]-t[i+1]<d)
    return dict(d=d,k=required,first=spans[0] if spans else None,begin=[complete,touched],
                free_max=free,sliding_min=min((v[2]for v in spans),default=None),
                start_bins=[r[0]for r in target])

def extremal(grid,d,r):
    t,n,live=prefix(grid)
    threshold=r['k']
    pairs=[(i,j) for i in live for j in live if i<=j and t[j]-t[i+1]<d and n[j+1]-n[i]>=threshold]
    need(pairs==[(3,66)],'unique edge pair')
    a,b=pairs[0]
    inner=n[b]-n[a+1]
    times=[t[a],t[a+1],t[b],t[b+1]]
    counts=[grid[a][1],grid[b][1]]
    excess=inner+sum(counts)-threshold
    inside=d-(t[b]-t[a+1])
    outside=times[3]-times[0]-d
    certainly=[grid[k][0]-inside for k in (a,b)]
    need(inside>0 and min(certainly)>0 and 0<=excess<min(counts),'margin')
    need(outside==inside+sum(certainly),'time balance')
    return dict(bins=[a,b],boundaries=times,edge_counts=counts,inner=inner,
                start_open=[t[b]-d,t[a+1]],certainly_outside=certainly,
                inside_ns=inside,inside_at_least=threshold-inner,outside_ns=outside,
                outside_at_most=excess)

def gap_after(all_bands,at):
    match=[(a,b) for a,b in zip(all_bands,all_bands[1:]) if a[0]<at*H<=a[1]]
    need(len(match)==1,'gap')
    x,y=match[0]
    # Integer durations in the excluded set (x.right, y.left].
    return [x[1],y[0],x[1]//H+1,y[0]//H]

def build(folder):
    src,peer=traces(folder)
    rows=[]
    for i,grid in enumerate(src):
        r=[ranks(grid,d) for d in TESTS]
        need(r[1]['free_max']==peer['rows'][i]['at_ms']['count'],'old maximum')
        q={key:bands(grid,free,outer)
           for key,free,outer in [('first_certain',False,False),('first_outer',False,True),
                                  ('free_certain',True,False),('free_outer',True,True)]}
        q.update(queries=r,twice_slack=[900000-r[0]['first'][3],r[1]['first'][2]-1000000])
        rows.append(q)
    any_top=union(x for row in rows for x in row['free_outer'])
    obj=dict(version=1,ref=REV,hashes=PINS,operations=[H,W],device=False,qualified=None,records=rows,
             possible_outer=any_top,gap=gap_after(any_top,1000000),
             edge=extremal(src[1],1000000,rows[1]['queries'][1]))
    verify(obj)
    return obj

def verify(document):
    d=document
    need(d['version']==1 and d['ref']==REV and d['operations']==[H,W] and
         d['hashes']==PINS and d['device'] is False and d['qualified'] is None,'scope')
    rows=d['records']
    need(len(rows)==3 and d['possible_outer']==union(x for r in rows for x in r['free_outer']),'trace union')
    gap=d['gap']
    need(gap==gap_after(d['possible_outer'],1000000) and gap[2:]==[1000158,1008628],'excluded')
    for i,row in enumerate(rows):
        for k in ('first_certain','first_outer','free_certain','free_outer'):
            parts=row[k]
            need(parts and parts==union(parts) and all(0<=l<=r for l,r in parts),'components')
        need(len(row['queries'])==len(TESTS),'lengths')
        for v,duration in zip(row['queries'],TESTS):
            k=v['k']
            need(v['d']==duration and (k-1)*W<duration*H<=k*W,'integer target')
            x=v['first']
            need(x[4]<k<=x[5] and x[0]<=x[1] and x[2]<x[3],'rank')
            need(v['begin'][0]<=v['begin'][1]<=v['free_max'],'window')
            need((v['begin'][0]>=k)==(x[3]<=duration) and (v['begin'][1]>=k)==(x[2]<duration),'hitting time')
            need((v['free_max']>=k)==(v['sliding_min']<duration)==bool(v['start_bins']),'sliding')
            for typ,n,edge in [('first_certain',v['begin'][0],0),('first_outer',v['begin'][1],1),
                               ('free_outer',v['free_max'],1)]:
                need(any(lo+edge<=duration*H<=hi for lo,hi in row[typ])==(n>=k),'duration band')
        early,ms,later=row['queries']
        need(row['twice_slack']==[900000-early['first'][3],ms['first'][2]-1000000]
            and min(row['twice_slack'])>0,'stability')
        need(ms['start_bins']==([3]if i==1 else []) and later['free_max']<later['k'],'fixed duration')
    u=d['edge']
    t0,t1,t2,t3=u['boundaries']
    v=rows[1]['queries'][1]
    need(u['bins']==[3,66] and u['start_open']==[t2-1000000,t1] and
         u['certainly_outside']==[t2-1000000-t0,t3-t1-1000000],'outer pieces')
    need(u['inside_ns']==1000000-t2+t1==7372 and u['outside_ns']==t3-t0-1000000==24629,'edge time')
    need(u['inner']+sum(u['edge_counts'])==v['free_max'] and u['outside_at_most']==v['free_max']-v['k']==16115 and
         u['inside_at_least']==v['k']-u['inner']==3084412,'edge count')
    return dict(samples=[r['queries'] for r in rows],gap=gap[2:],
                jitter_twice=[min(r['twice_slack'][j] for r in rows) for j in range(2)],edge=u)

if __name__=='__main__':
    obj=json.loads((HERE/'pm_bands.json').read_bytes())
    if len(sys.argv)>1:
        need(obj==build(sys.argv[1]),'recomputed bands')
    print('Excluded integer lengths in ns',verify(obj)['gap'])
