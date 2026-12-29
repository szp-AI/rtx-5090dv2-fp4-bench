"""Reconstruct the monitoring holds, three-in-flight host windows, and device witnesses."""
from pathlib import Path
from hashlib import sha256
from bisect import bisect_left,bisect_right
import sys,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import solve81 as s
from solve81 import need
R=HERE.parent if (HERE.parent/'r74').is_dir() else HERE.parent/'release'
OLD=R/'r74'
SEAL='9ffbc8146b8a79843f636ed21815ddb94ecd09c0450cf0610118b144bb07f7b2'
def digest(b):return sha256(b).hexdigest()
def pin(f,h):
    need(f.is_file() and not f.is_symlink(),'path')
    data=f.read_bytes()
    need(digest(data)==h,'hash '+f.name)
    return data
for ln in pin(OLD/'SHA256SUMS',SEAL).decode('ascii').splitlines():
    h,k=ln.split('  ')
    need(Path(k).name==k,'name')
    pin(OLD/k,h)
sys.path.insert(0,str(OLD))
import parts74,paired74
from plan74 import FLIGHT,enc
def holds(d):
    paired74.verify(d)
    m=d['samples'];w=d['segment'];r=w['rows']
    need(FLIGHT==3,'queue depth')
    events=[]
    for i,delay,n,a,b in d['rechecks']:
        need(n>0 and m[i]['retry_bad'] and delay>=88_000_000,'recheck')
        events.append([a['power1_ns'],b['census0_ns'],i,'retry'])
    for i,mask,_,x,y,*_ in d['paired_queries']:
        if mask==2:events.append([x,y,i,'backup'])
    events.sort()
    need(len({v[2] for v in events})==len(events),'holds overlap')
    edge={};out=[]
    for col,key in [(5,'return'),(7,'signature')]:
        points=[q[col] for q in r]
        need(all(v<u for v,u in zip(points,points[1:])),'nonincreasing')
        delta=[v-u for u,v in zip(points,points[1:])]
        indices=[j+1 for j,v in enumerate(delta) if v>100_000_000]
        selected=[delta[i-1] for i in indices]
        need(indices and selected and len(indices)<len(delta),'classification')
        gap=max(x for x in delta if x<=100_000_000)
        edge[key]=dict(n=len(indices),others_max_ns=gap,minimum_ns=min(selected),
                maximum_ns=max(selected),total_ns=sum(selected))
        targets=[bisect_right(points,begin) for begin,end,_,_ in events]
        need(indices==targets and all(points[j-1]<=x<y<=points[j] for j,(x,y,i,label)
              in zip(indices,events,strict=True)),'indices')
        if col==5:reference=indices
        else:need(indices==reference,'groups differ')
    for j,(x,y,i,label) in zip(reference,events,strict=True):
        u=m[i];k=j+3
        need(0<j and k<len(r) and r[k-1][3]<=u['start_ns']<=x<y<=u['sample_ns']<=r[j][5],
             'same iteration')
        need(r[j-1][5]<=u['start_ns']<=r[j-1][7] and r[j][7]>=u['sample_ns'],'relative order')
        need(r[j][6]<=r[k][0]<r[k][1],'flight')
        out.append([j,i,label,y-x,u['sample_ns']-u['start_ns'],r[j][7]-r[j-1][7],r[k][1]-r[j-1][5]])
    need(all(x[0]+3<=y[0] and r[x[0]+3][1]<=r[y[0]-1][5] for x,y in zip(out,out[1:])),'distinct')
    return dict(gaps=edge,events=out,retries=len(d['rechecks']),backups=len(out)-len(d['rechecks']),
        first_only=sum(p[1]==1 for p in d['paired_queries']),hold_ns=sum(u[3] for u in out),
        monitor_ns=sum(u[4] for u in out),flight_ns=sum(u[6] for u in out)),events
def clipped(spans,early,late,cap):
    # Sum upper bounds from all potentially intersecting events. Also subtract
    # the union of the support intervals. The stronger lower bound is retained.
    ends=[q[3] for q in late];starts=[q[2] for q in early]
    minimum=maximum=most=0
    for x,y in spans:
        i=bisect_right(ends,x);k=bisect_left(starts,y)
        total=cover=mandatory=0;tail=x
        for j in range(i,k):
            l=max(x,starts[j]);h=min(y,ends[j])
            need(l<h,'support')
            total+=min(cap[j],h-l)
            cover+=max(0,h-max(l,tail));tail=max(tail,h)
            mandatory+=max(0,min(y,early[j][3])-max(x,late[j][2]))
        need(0<=mandatory<=min(total,cover)<=y-x,'clip')
        minimum+=y-x-min(total,cover);maximum+=y-x-mandatory
        most=max(most,k-i)
    return dict(at_least_ps=minimum,at_most_ps=maximum,most_candidates=most)
def check(d,prior):
    m,events=holds(d)
    w=d['segment'];r=w['rows'];n=len(r);l=w['start_ns']*1000;u=w['end_ns']*1000
    need(prior['shots']==w['units']==n and prior['span_ps']==u-l,'scope')
    trials=[]
    for g,base in zip((0,1,5,10),prior['trial'],strict=True):
        need(base['permille']==g and base['pad_ps']==2_000_000 and base['feasible'],'reference')
        rows=s.make(r,g)
        a,p,q,caps=s.solve(rows,l,u)
        need(base['witness']==a['first']['sha'],'earlier clock schedule')
        groups=[];signed=[]
        for j,*_ in m['events']:
            k=j+3
            bound=sum(caps[j:k]);timed=sum(t[10]*(1000+g)+2_000_000 for t in r[j:k])
            host=(r[k][1]-r[j-1][5])*1000-timed
            refined=p[k][2]-q[j-1][3]-bound
            need(0<host<=refined,'positive gap')
            groups.append([j,host,refined])
            signed.append((r[j-1][7]*1000,r[j][7]*1000))
        need(sum(h[2] for h in groups)<=a['minimum']['outside_ps'],'global bound')
        a.update(permille=g,flight_ps=sum(h[1] for h in groups),expanded_ps=sum(h[2] for h in groups),
            receipt=clipped(signed,p,q,caps),hold=clipped([(x*1000,y*1000) for x,y,_,_ in events],p,q,caps))
        trials.append(a)
    need(all(x['maximum']['outside_ps']<=y['maximum']['outside_ps'] and
             x['minimum']['outside_ps']>=y['minimum']['outside_ps'] for x,y in zip(trials,trials[1:])),'nested')
    return dict(source=prior['source'],n=n,span_ps=u-l,observed_ns=sum(x[10] for x in r),
        monitoring=m,sensitivity=trials,target_qualified=None)
def calculate():
    catalog=json.loads((OLD/'catalog74.json').read_bytes())
    ref=json.loads((OLD/'streams74.json').read_bytes())
    ans={}
    for key in ('pilot','duration'):
        blob=parts74.unpack(catalog[key],key)
        need(digest(blob)==ref[key]['source'],'source')
        ans[key]=check(parts74.unpack_data(blob),ref[key])
    return ans
if __name__=='__main__':
    data=enc(calculate())
    if sys.argv[1:]==['--verify']:
        need(data==(HERE/'timing81.json').read_bytes().strip(),'result')
        print('Verified bounds and extremal assignments for both captures')
    elif len(sys.argv)==1:print(data.decode())
    else:raise ValueError('arguments')
