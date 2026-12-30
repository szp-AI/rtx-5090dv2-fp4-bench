"""Check both PM edges and individual block brackets without fixing a common epoch."""
from pathlib import Path
from itertools import accumulate
import json,gzip,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r57').is_dir() else HERE.parent/'release'
sys.path.insert(0,str(HERE))
import match102 as m
from match102 import need,digest
def enc(q):return json.dumps(q,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def locked(k,h):
    p=ROOT/k;need(p.is_file() and not p.is_symlink(),'input')
    blob=p.read_bytes();need(digest(blob)==h,'hash '+k)
    return blob
H55='2bc53b3efac297ef0a18d775307b4e90c1e8e6a87712da0ce084be5c62bbb8d6'
H57='d3094041419684018e02147de3d9a2a49eee0812015cde9c0e9046ce6eb4c63e'
for line in locked('r57/SHA256SUMS',H57).decode().splitlines():
    h,k=line.split('  ')
    need(Path(k).name==k,'file')
    locked('r57/'+k,h)
sys.path.insert(0,str(ROOT/'r57'))
import bounds as b
U=32768
G=3352000
MS=10**6
Q=2*G
PADS=[0,32,1024,4000,16000]
GOALS=[500000,900000,950000,1000000,1500000,2000000]
def rows():
    pm=json.loads(gzip.decompress(locked('r55/fp4_bins.json.gz',H55)))
    for key in ('fp4','int8','h16','h32'):
        for j,(v,g) in enumerate(b.load(key)['count']):
            b.check(v,g,'count')
            if key=='fp4':need(pm[j]==[[r[0],r[3]] for r in v],'same bins')
            parts=list(b.segments(g))
            edges=list(accumulate([r[0] for r in v],initial=0))
            values=[r[3] for r in v]
            yield key,j,parts,edges,values,b.onset(v)
def pairs(edges,values):
    need(len(edges)==len(values)+1 and edges[0]==0 and edges[-1]>MS,'grid')
    total=list(accumulate(values,initial=0))
    outer=fixed=(0,-1,-1)
    possible=[]
    for i in range(len(values)):
        for j in range(i,len(values)):
            full=edges[j+1]-edges[i]
            inner=max(0,edges[j]-edges[i+1])
            count=total[j+1]-total[i]
            top=min(G*full,count*U)
            if top>inner*G:outer=max(outer,(top,i,j))
            if inner<MS<=full:
                fixed=max(fixed,(count,i,j))
                if count*U>=MS*G:
                    inside=total[j]-total[i+1]
                    need(j>i,'more than one bin')
                    required=(MS*G+U-1)//U-inside
                    possible.append([i,j,MS-inner,inside,required,count])
    return list(outer),list(fixed),possible

def split(parts,edges,values,offset,limit,i,j,records):
    # Insert two zero-mass intervals. The ENTIRE mass of both
    # outer bins is thereby assigned to their portions inside the window.
    s=[(x*Q,y*Q) for x,y in parts];a=[k*Q for k in edges]
    lo,hi=[k*Q for k in offset]
    delta=2*limit-(a[j]-a[i+1])
    need(delta>0,'edge width')
    for weight in (2,1,3):
        x=a[i+1]-delta*weight//4;y=x+2*limit
        if not(a[i]<x<a[i+1]<=a[j]<y<a[j+1]):continue
        z=a[:i+1]+[x]+a[i+1:j+1]+[y]+a[j+1:]
        t=values[:i]+[0]+values[i:j+1]+[0]+values[j+1:]
        out=m.assign(s,z,t,b.unit,lo,hi)
        if out is None:continue
        cert=m.audit(s,z,t,b.unit,lo,hi,out)
        if records is not None:records.append(out)
        amount=sum(v for k,jj,v in out if i<k<=j+1)
        need(amount==sum(values[i:j+1]) and y-x==2*limit,'duration and count')
        return dict(begin=x,end=y,denominator=Q,left=i,right=j,count=amount,allocation=cert)
    raise ValueError('no outer certificate')
def unit_change(parts,edges,v,offset,records):
    need(edges[3]<56000<60000<edges[4] and edges[66]<1060000<edges[67],'cut')
    need(v[3]==1956574 and v[66]==1143953,'public bins')
    # Time is in whole ns here. Only bin 3 changes its internal allocation.
    edges2=edges[:4]+[56000,60000]+edges[4:67]+[1060000]+edges[67:]
    k=(MS*G+U-1)//U
    extra=sum(v[3:67])-k
    need(extra==16115,'headroom')
    f=v[:3]+[extra,0,v[3]-extra]+v[4:67]+[0]+v[67:]
    out=m.assign(parts,edges2,f,b.unit,*offset)
    need(out is not None,'high case')
    # Select one job that can serve either subinterval for every d.
    j=next(j for i,j,n in out if i==5 and parts[j][0]+offset[1]<=56000)
    g=list(f);g[3]+=1;g[5]-=1
    unique={(i,k):v for i,k,v in out}
    unique[5,j]-=1;unique[3,j]=unique.get((3,j),0)+1
    edited=[(i,j,n) for (i,j),n in sorted(unique.items()) if n]
    cases=[]
    for amounts,moves in ((f,out),(g,edited)):
        cert=m.audit(parts,edges2,amounts,b.unit,*offset,moves)
        if records is not None:records.append(moves)
        original=amounts[:3]+[sum(amounts[3:6])]+amounts[6:68]+[sum(amounts[68:70])]+amounts[70:]
        need(original==v,'collapse')
        top=pairs(edges2,amounts)[1][0]
        observed=sum(n for i,jj,n in moves if 5<=i<=68)
        need(top==observed,'exact maximum in both refinements')
        cases.append(dict(count=top,ops=top*U,delta_ops=top*U-G*MS,allocation=cert))
    need(cases[0]['count']==k and cases[1]['count']==k-1,'neighbor')
    return dict(job=j,bin=3,windows=[[48035,56000],[60000,64035]],window=[60000,1060000],cases=cases)
def result(records=None):
    allrows=[]
    for tag,i,parts,edges,v,origin in rows():
        fit=m.fit(parts,edges,v,b.unit,records)
        lo,hi=fit['open_ns']
        need(fit['allocation'] and lo<origin<hi,'constructive alignment')
        need([lo,hi]==b.prefix_check(parts,edges,list(accumulate(v,initial=0))),'prefix')
        row=dict(kind=tag,index=i,bins=len(v),segments=len(parts),onset=origin,
             margin=min(origin-lo,hi-origin),**fit)
        if tag=='fp4':
            outer,fixed,possible=pairs(edges,v)
            row['prefix']=[m.anchored(parts,edges,v,b.unit,lo,hi,GOALS,U,G,pad) for pad in PADS]
            row['longest']=split(parts,edges,v,(lo,hi),*outer,records)
            row['at_ms']=split(parts,edges,v,(lo,hi),MS*G,*fixed[1:],records)
            need(outer[0]==U*row['longest']['count'] and fixed[0]==row['at_ms']['count'],'best')
            row['eligible']=possible
            if i==1:
                need(len(possible)==1 and possible[0][:2]==[3,66],'one pair')
                row['neighbor']=unit_change(parts,edges,v,(lo,hi),records)
            else:need(not possible,'excluded')
        allrows.append(row)
    return dict(source=[H55,H57],per_segment=b.unit,goal_ops_ns=G,credit=U,rows=allrows,
        device_run=False,instantaneous_limit=None,sustained_verdict=None,pm_time_model=True)
if __name__=='__main__':
    f=HERE/'alignment102.json'
    need(sys.argv[1:] in ([],['--create'],['--pipe']),'mode')
    logs=[] if sys.argv[1:]==['--pipe'] else None
    data=result(logs);raw=enc(data)+b'\n'
    if sys.argv[1:]==['--create']:
        with f.open('xb') as dest:dest.write(raw)
    need(raw==f.read_bytes(),'canonical')
    if logs is not None:print(enc(logs).decode())
    else:print('Time offsets',len(data['rows']),'steps',[r['prefix'][0]['units_at_threshold'] for r in data['rows'][:3]])