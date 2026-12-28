"""Rejection of repeated or confounded receipt neighborhoods. No device access.
Outputs contain only counts and unordered window integrals. No mining controls.
"""
from pathlib import Path
from bisect import bisect_left,bisect_right
from collections import Counter
from statistics import median
import sys,json,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from prl_review import require,Log,read,DAY,GOAL
from prl_overlap import NVML,FIELDS,B,CLOCK_STEP,table
from power_window import STEPS,walls,guard
OFFSETS=[0]+[i*j for i in range(30,361,30) for j in [-1,1]]
FILTERS=(('low_util',11,75),('low_instant',8,300000),('low_average',7,370000))
def merging(log,left,right,failures):
    """Log seconds are discrete. Intersect closure-to-next-job intervals with the window."""
    spans=[];n=0;clipped=0;no_follow=0
    for p in log.parts:
        if p['last']<=left or p['first']>right:continue
        jobs=p['jobs']
        for t,kind,*_ in p['outcomes']:
            if kind!='closed' or t>right:continue
            # In the same second a new job might precede or follow the
            # disconnect. Use the next strictly later label in the estimate.
            k=bisect_right(jobs,t)
            close=p['last'] if k==len(jobs) else jobs[k]
            if close<=left:continue
            n+=int(left<t<=right)
            no_follow+=int(k==len(jobs) or close>right)
            clipped+=int(t<left or close>right)
            a,b=max(t,left),min(close,right)
            if spans and a<=spans[-1][1]:spans[-1][1]=max(b,spans[-1][1])
            else:spans.append([a,b])
    lengths=sorted(b-a for a,b in spans)
    problems=[v for v in failures if left<v<=right]
    matched=sum(any(a<=t<=b for a,b in spans) for t in problems)
    return dict(closed=n,combined=lengths,clipped=clipped,unobserved_return=no_follow,
             failed_status=len(problems),failed_at_closure=matched)
def near(data,receipts,left,right):
    size=right-left
    positions={(t+d-left-1)%size for t in receipts for d in (-1,0,1) if left<t+d<=right}
    # Shift first, then test a non-wrapping neighborhood at the edges.
    def view(shift):
        if shift==0:return positions
        return {t+d for t in ((k+shift-left-1)%size for k in receipts) for d in (-1,0,1) if 0<=t+d<size}
    counts={k:Counter(t-left-1 for t,z in data if z[j]<threshold) for k,j,threshold in FILTERS}
    all_rows=Counter(t-left-1 for t,z in data)
    samples={k:dict(low=sum(v.values()),near=[]) for k,v in counts.items()}
    joined=[]
    for offset in OFFSETS:
        picked=view(offset)
        joined.append(sum(all_rows.get(t,0) for t in picked))
        for name,times in counts.items():
            samples[name]['near'].append(sum(n for t,n in times.items() if t in picked))
    return dict(samples=len(data),seconds=len(all_rows),repeated=len(data)-len(all_rows),nearby=joined,filters=samples)
def single(lookup,t,step):
    v=[lookup.get(t+dt) for dt in range(-15,16)]
    if any(k is None for k in v) or not all(b[0]==a[0]+1 and b[1]>a[3] and
       abs(b[3]-a[3]-step)<=CLOCK_STEP and abs(b[15]-a[15]-b[3]+a[3])<=CLOCK_STEP for a,b in zip(v,v[1:])):
        return 'clock'
    if any(z[5]!=400000 or z[6]!=400000 for z in v):return 'limit'
    out=[]
    for mid in (5,15,25):
        a,b=v[mid-1],v[mid+3]
        dt=(b[2]+b[1])-(a[2]+a[1]);delta=b[4]-a[4]
        require(dt>0 and delta>=0,'counter')
        out.extend([dt,delta,min(z[11] for z in v[mid-1:mid+2])])
    return out
def group(log,rows,sec,step,left,right):
    data=[(t,z) for t,z in zip(sec,rows,strict=True) if left<t<=right]
    times=[t for t,kind,*_ in log.events if kind=='ok' and left<t<=right]
    raw=near(data,times,left,right)
    seen={}
    for t,v in data:seen[t]=None if t in seen else v
    jobs=[q for p in log.parts for q in p['jobs']]
    all_r=log.receipts
    rejects={k:0 for k in ('boundary','event','job','clock','limit')}
    good=[]
    for t in times:
        if t-15<=left or t+15>right:key='boundary'
        elif bisect_right(all_r,t+15)-bisect_left(all_r,t-15)!=1:key='event'
        elif bisect_right(jobs,t+15)>bisect_left(jobs,t-15):key='job'
        else:
            q=single(seen,t,step)
            if isinstance(q,list):
                good.append(q);continue
            key=q
        rejects[key]+=1
    require(len(good)+sum(rejects.values())==len(times),'selection')
    return dict(accepted=len(times),rejected=rejects,windows=sorted(good),raw=raw)
def export(log,meters,epoch,traces,anchor,complete):
    fail=[s[3]//B-epoch for s in traces if not s[4]]
    out=dict(schema='local-receipt-energy-1',offsets=OFFSETS,filters=[list(q) for q in FILTERS],
           stage='full' if complete else 'first_half',periods={})
    for name,begin,stop in [('discovery',0,DAY//2),('second',DAY//2,DAY),('after_15min',DAY//2+900,DAY)]:
        if name!='discovery' and not complete:continue
        left=anchor+begin;right=anchor+stop
        require(log.left<=left<right<=log.right,'period not ready')
        values=[group(log,raw,utc,step,left,right) for raw,utc,step in meters]
        out['periods'][name]=dict(seconds=right-left,receipts=log.interval(left,right)['accepted'],
            closure=merging(log,left,right,fail),meters=values)
    return out
def build(src,epoch,api,banks,anchor,complete):
    import fixed_time as schedule
    log=Log(read(src));traces=table(api,FIELDS)
    schedule.require_plan(log.binding,epoch,anchor,schedule.ADDITIONAL)
    require(len(banks)==(2 if complete else 1),'sensors')
    m=[]
    for k,((power,method),step) in enumerate(zip(banks,STEPS)):
        raw=table(power,NVML);meta=json.loads(Path(method).read_bytes())
        guard(raw,meta,step,complete)
        m.append((raw,[v//B-epoch for v in walls(raw,meta)],step))
    return export(log,m,epoch,traces,anchor,complete)
def pct(n,d):return n*100/d if d else None
def summarize(q,seconds,receipts):
    data=q['raw'];n=data['samples'];count=data['nearby']
    require(q['accepted']==receipts and n==data['seconds']+data['repeated'] and 0<data['seconds']<=seconds,'timing')
    require(len(count)==len(OFFSETS) and all(type(c) is int and 0<=c<=n for c in count),'background')
    require(set(data['filters'])=={g[0] for g in FILTERS},'thresholds')
    stats={}
    for name,t in data['filters'].items():
        u=t['near'];m=t['low']
        require(type(m) is int and 0<=m<=n and len(u)==len(count) and
           all(type(x) is int and max(0,c+m-n)<=x<=min(m,c) for x,c in zip(u,count)),'set identities')
        stats[name]=dict(total_low=m,near_low=u[0],near_fraction_pct=pct(u[0],m),shift_max=max(u[1:]),
               shift_median=median(u[1:]),low_near_pct=pct(u[0],count[0]),low_far_pct=pct(m-u[0],n-count[0]))
    r=q['rejected'];pa=q['windows']
    require(set(r)=={'boundary','event','job','clock','limit'} and all(type(v) is int and v>=0 for v in r.values()) and
         sum(r.values())+len(pa)==q['accepted'] and sorted(pa)==pa,'eligibility')
    summary=dict(total=n,covered_pct=pct(data['seconds'],seconds),near=count[0],raw=stats,eligible=len(pa))
    if not pa:return summary
    for v in pa:
        require(len(v)==9 and all(type(x) is int and x>=0 for x in v),'shape')
        for dt,dE,util in zip(v[0::3],v[1::3],v[2::3],strict=True):
            require(7*B<dt<9*B and dE*2*10**6<2000*dt and util<=100,'readings')
    per=[[v[k+1]*2e6/v[k] for k in [0,3,6]] for v in pa]
    avg=lambda x:sum(x)/len(x)
    left,center,right=[avg(x) for x in zip(*per)]
    diff=[.5*(x+z)-y for x,y,z in per]
    energetic=avg(diff)
    summary.update(mean_W=[left,center,right],change_W=energetic,median_change_W=median(diff),
          shoulders_minus_center_W=[left-center,right-center],lower_center_count=sum(x>0 for x in diff),
          low_util_counts=[sum(v[k]<75 for v in pa) for k in [2,5,8]],equivalent_J=4*energetic,
          conditional_all_ack_W=4*energetic*receipts/seconds)
    return summary
def verify(d):
    require(d['schema']=='local-receipt-energy-1' and d['stage'] in ('first_half','full') and
           d['offsets']==OFFSETS and d['filters']==[list(v) for v in FILTERS],'format')
    all_days=d['stage']=='full'
    require(set(d['periods'])==({'discovery','second','after_15min'} if all_days else {'discovery'}),'splits')
    out={}
    for key,p in d['periods'].items():
        s=p['seconds'];r=p['receipts'];c=p['closure'];v=c['combined']
        require(s==43200-900*(key=='after_15min') and type(r) is int and r>=0 and
            len(p['meters'])==1+int(all_days),'width')
        require(sorted(v)==v and sum(v)<=s and all(type(k) is int and k>=0 for k in v) and
            0<=c['failed_at_closure']<=c['failed_status'] and 0<=len(v)<=c['closed']+c['clipped'],'closure')
        out[key]=dict(seconds=s,receipts=r,meters=[summarize(q,s,r) for q in p['meters']],
                   close_spans=len(v),time_to_job=sum(v),conditional_at400_th=GOAL*sum(v)/s,
                   one_second_variation_th=GOAL*min(s,sum(v)+len(v))/s)
    if all_days:
        require(out['second']['receipts']>=out['after_15min']['receipts'],'subperiod')
    return out
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('output',type=Path)
    a.add_argument('--input',nargs=6,metavar=('HISTORY','EPOCH','API','POWER','METHOD','ANCHOR'))
    a.add_argument('--secondary',type=Path)
    args=a.parse_args()
    if args.input:
        src,e,api,p,m,u=args.input
        banks=[(p,m)]
        if args.secondary:banks.append((args.secondary/'power.csv',args.secondary/'method.json'))
        d=build(src,int(e),api,banks,int(u),bool(args.secondary));verify(d)
        if not args.output.exists():
            with args.output.open('xb') as f:f.write(json.dumps(d,allow_nan=False,sort_keys=True,separators=(',',':')).encode())
        require(d==json.loads(args.output.read_bytes()),'different summary')
    print(json.dumps(verify(json.loads(args.output.read_bytes())),indent=2))

