"""Offline endpoint sensitivity study. No NVML calls, accounts, device access or traffic."""
from pathlib import Path
from fractions import Fraction
import statistics,json,sys,gzip,hashlib,bisect,re
here=Path(__file__).resolve().parent
source=here.parent/'r41'/'measurements.json.gz'
R41='dfd19705dcb6b416ed8eb87045f75d5ce3aa4e9634a17ee527849e4d9bedb005'
R34='30d8071ea4572e5419263c79ba63f41f614060dee3ad7b36b95d582ffd0034f3'
GAP='7932ec04a31ec90ef1fd04a28d9c23ae9701dbdb18ae41220a4979b83f114310'
PRIOR='337646c22862d3755cb68507dc3c414e450b5866e56625f3c78801cfd74ce740'
def need(value,msg):
    if not value:raise ValueError(msg)
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def read(f):
    b=f.read_bytes()
    return json.loads(gzip.decompress(b) if f.suffix=='.gz' else b)
def manifest():
    files=set()
    for x in (here/'SHA256SUMS').read_text('ascii').splitlines():
        h,f=x.split('  ')
        need(f not in files and re.fullmatch('[-A-Za-z0-9_.]+',f) and digest(here/f)==h,'manifest '+f)
        files.add(f)
    need(files==set('counter_gaps.json prior.json.gz audit_power.py test_power.py README.md .gitattributes LICENSE'.split()),'release set')
    need(digest(here/'counter_gaps.json')==GAP and digest(here/'prior.json.gz')==PRIOR,'pinned data')
    need(digest(source)==R41,'R41 archive')
    need(digest(source.parent/'lt_runner.py')=='4de8207b58b39ff5af8b84f8d692d4cebc95d45a0446251439a6f5ad00d8d9d3','meter source')
    need(digest(here.parent/'r38/DV2-Run/core.py')=='080f27eb73a876fb840a37dcc0f0882ceab719e80ef2bc63d5bae5838a56eb90','telemetry source')
def reconstruct(archive,gaps):
    need(gaps['base_sha256']==R41 and gaps['unit']=='mJ' and
        gaps['definition']=='next first minus previous last','link')
    increments=gaps['gaps'];w=archive['windows']
    need(len(w)==24 and len(increments)==23 and archive['complete'] is True and archive['scored'] is False,'windows')
    need(all(type(i) is int and i>=0 for i in increments),'energy increment')
    groups=[]
    offset=0;prev_clock=-1
    for i,r in enumerate(w):
        if i:offset=groups[-1][-1][2]+increments[i-1]
        m=r['meter'];g=[]
        need(len(m)>=2 and m[0][2]==0 and m[0][1]<=r['start']<r['end']<=m[-1][0],'bracket')
        last=-1
        for j,(a,b,e,z) in enumerate(m):
            need(all(type(x) is int for x in (a,b,e)) and prev_clock<a<=b and 0<=e and last<=e,'sample order')
            need(z['limit']==400 and 0<z['W']<600 and z['C']<63 and z['flags']&232==0,'guard')
            if 0<j<len(m)-1:need(r['start']+j*10**9<=a<=b<=r['end'],'cadence')
            g.append((a,b,offset+e,(i,j)))
            prev_clock=b;last=e
        groups.append(g)
    need(len(groups[17])==2 and w[17]['role']=='rank' and w[17]['kind']=='longk' and
         w[23]['role']=='holdout' and w[23]['kind']=='square' and len(groups[23])==22,'roles')
    need(sum(map(len,groups))==69,'sample count')
    return groups
def span(left,right):
    # The energy call is inside the recorded API bracket. These ranges omit
    # sensor and counter staleness and any error in the reported joules.
    a,b,e,_=left
    c,d,f,_=right
    need(a<=b<c<=d and 0<=e<=f,'span')
    delta=f-e
    middle=Fraction(c+d-a-b,2)
    return dict(mJ=delta,ms=float(middle/10**6),W=float(delta*10**6/middle),
             call_only_W=[delta*10**6/(d-a),delta*10**6/(c-b)])
def witness(points,ceiling,lag):
    # Under a diagnostic constant ceiling H, the effective sample times must
    # differ by at least dE/H. Greedily choose each earliest legal time.
    need(type(ceiling) is int and ceiling>0 and lag>=0,'model')
    answer=[]
    for i,(a,b,e,_) in enumerate(points):
        q=Fraction(a)-lag
        if i:
            diff=e-points[i-1][2]
            need(diff>=0,'energy reversal')
            q=max(q,answer[-1]+Fraction(diff*10**6,ceiling))
        if q>b:return None
        answer.append(q)
    return answer
def bound(points,ceiling):
    need(type(ceiling) is int and ceiling>0 and len(points)>=2,'ceiling')
    # Max over ordered pairs. Units are ns * W. No floating point decisions.
    num,i,j=max(((y[2]-x[2])*10**6-ceiling*(y[1]-x[0]),i,j)
        for i,x in enumerate(points) for j,y in enumerate(points) if i<j)
    exact=Fraction(max(num,0),ceiling)
    w=witness(points,ceiling,exact)
    need(w is not None,'constructive witness')
    for k,(t,r) in enumerate(zip(w,points)):
        need(r[0]-exact<=t<=r[1],'time bounds')
        if k:need((t-w[k-1])*ceiling>=(r[2]-points[k-1][2])*10**6,'energy bounds')
    if exact>0:
        need(witness(points,ceiling,exact-Fraction(1,ceiling)) is None,'minimality')
    return dict(ceiling_W=ceiling,required_lag_ms=float(exact/10**6),exact_ns=str(exact),
            binding=[points[i][3],points[j][3]] if num>0 else None)
def summary(y):
    need(len(y)>0,'empty')
    return dict(n=len(y),minimum=min(y),median=statistics.median(y),maximum=max(y))
def prior(data,duration_ns):
    need(data['fields']==['elapsed_ns','energy_delta_mJ','power_usage_mW'] and
          data['parent_sha256']==R34,'R34 definition')
    r=data['rows']
    need(len(r)==1564 and r[0][:2]==[0,0] and all(len(x)==3 and all(type(z) is int for z in x)
            and x[2]>0 for x in r),'R34 count')
    need(all(x[0]<y[0] and x[1]<=y[1] for x,y in zip(r,r[1:])),'R34 order')
    t=[row[0] for row in r];q=[row[1] for row in r]
    change=[j for j in range(1,len(r)) if q[j]>q[j-1]]
    need(len(change)==325,'R34 update count')
    dt=[(t[j]-t[i])/1e6 for i,j in zip(change,change[1:])]
    jump=[q[j]-q[j-1] for j in change]
    first,last=change[0],change[-1]
    windows=[]
    for delay in duration_ns:
        p=[];err=[]
        for i,start in enumerate(t):
            stop=start+delay
            j=bisect.bisect_left(t,stop)
            if j==len(t):break
            if abs(t[j-1]-stop)<abs(t[j]-stop):j-=1
            dt_ns=t[j]-start
            need(dt_ns>0 and abs(dt_ns-delay)<12000000,'endpoint too far')
            p.append((q[j]-q[i])*10**6/dt_ns)
            err.append(abs(dt_ns-delay)/1e6)
        windows.append(dict(requested_ms=delay/1e6,max_mismatch_ms=max(err),rates_W=summary(p)))
    return dict(changes=len(change),step_ms=summary(dt),jump_mJ=summary(jump),
      measured_power_W=statistics.mean(row[2] for row in r)/1000,
      change_aligned_W=(q[last]-q[first])*10**6/(t[last]-t[first]),windows=windows)
def analyze(original=None):
    manifest()
    d=read(source)
    p=read(here/'prior.json.gz')
    if original:
        need(digest(original)==R34,'R34 parent pin')
        a=read(original)
        r=a['raw']
        need(a['benchmark_context'] is True and all(v[1]['limit']==400 for v in a['safe']),'R34 settings')
        need(p['rows']==[[z[0]-r[0][0],z[1]-r[0][1],z[9]] for z in r],'R34 projection')
    groups=reconstruct(d,read(here/'counter_gaps.json'))
    points=[x for g in groups for x in g]
    records=d['windows']
    whole=span(points[0],points[-1])
    w=[]
    for i,(g,r) in enumerate(zip(groups,records)):
        q=span(g[0],g[-1])
        w.append(dict(index=i,kind=r['kind'],role=r['role'],window_ms=(r['end']-r['start'])/1e6,
            first_W=r['meter'][0][3]['W'],last_W=r['meter'][-1][3]['W'],**q))
    hold=groups[23]
    spectrum={}
    for step in [1,2,5,10,20,21]:
        y=[span(a,b)['W'] for a,b in zip(hold,hold[step:])]
        spectrum[str(step)]=summary(y)
    high=max(range(len(hold)-1),key=lambda i:span(hold[i],hold[i+1])['W'])
    need(high+2<len(hold),'pair unavailable')
    pair=dict(start_sample=high,first=span(hold[high],hold[high+1]),
          second=span(hold[high+1],hold[high+2]),joined=span(hold[high],hold[high+2]))
    ceilings=[395,398,399,400,401,405,410,420,435]
    def midpoint_ns(g):
        return round(Fraction(sum(g[-1][:2])-sum(g[0][:2]),2))
    ref=prior(p,[10**9,midpoint_ns(groups[17]),2*10**9,5*10**9,10*10**9,20*10**9,midpoint_ns(hold)])
    return dict(scope='historical endpoint sensitivity, no physical calibration',sample_count=len(points),
         complete_span=whole,windows=w,joined_warm_rank=span(groups[16][0],groups[17][-1]),
         joined_warm_holdout=span(groups[22][0],groups[23][-1]),holdout_W=spectrum,high_pair=pair,
         conditional_lag_all=[bound(points,c) for c in ceilings],
         conditional_lag_holdout=[bound(hold,c) for c in ceilings],prior=ref,
         actual_delay_ms=None,calibrated_W=None,continuous_limit_certified=None,device_pass=None)
if __name__=='__main__':
    result=analyze(Path(sys.argv[1]) if len(sys.argv)>1 else None)
    print(json.dumps(result,indent=2,allow_nan=False))
