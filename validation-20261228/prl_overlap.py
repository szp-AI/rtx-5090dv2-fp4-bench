"""Align local API, numeric receipt log and optional NVML power trace.
All clocks are read-only. Report clock drift and mismatches without changing
or excluding the original elapsed time in the main 24-hour estimate.
"""
from pathlib import Path
import bisect,csv,io,gzip,json,sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prl_review import Log,read,rate,require,dist,WORK,DAY
B=10**9
FIELDS='n mono_ns finished_ns utc_ns ok uptime accepted invalid hps share_work eta_ms effort_bp fee_bp power_w temp_C util core_mhz mem_mhz ping_ms pool_online last_share_utc'.split()
NVML='index enter_ns energy_ns exit_ns delta_mJ limit_mW enforced_mW avg_mW instant_mW usage_mW C util sm_mhz mem_mhz flags wall_delta_ns'.split()
def table(path,fields):
    b=Path(path).read_bytes()
    if b[:2]==b'\x1f\x8b':b=gzip.decompress(b)
    if not b.endswith(b'\n'):b=b.rpartition(b'\n')[0]
    t=csv.reader(io.StringIO(b.decode('ascii')))
    require(next(t)==fields,'csv layout')
    a=[]
    for row in t:
        require(len(row)==len(fields),'row length')
        a.append([int(x) if x else None for x in row])
    require(a and all(x[0]<y[0] for x,y in zip(a,a[1:])),'order')
    return a
def closest(x,T):
    k=bisect.bisect_left(T,x)
    return min((j for j in (k-1,k) if 0<=j<len(T)),key=lambda j:abs(T[j]-x))
def align(api,nv,origin):
    require(all(r[1]<=r[2]<=r[3] and r[4]>=0 for r in nv),'power samples')
    require(all(x[3]<y[1] and x[4]<=y[4] for x,y in zip(nv,nv[1:])),'energy order')
    # Keep order in the primary sequence even if UTC stepped backwards.
    times=[origin+v[-1] for v in nv]
    idx=sorted(range(len(nv)),key=times.__getitem__);utc=[times[i] for i in idx]
    reversals=sum(t1<=t0 for t0,t1 in zip(times,times[1:]))
    links=[]
    for v in api:
        t=v[3]+(v[2]-v[1])//2
        j=idx[closest(t,utc)]
        if abs(t-times[j])<=750_000_000:links.append((v,j,(t-times[j])/1e6))
    require(len(links)>1 and links[0][1]<links[-1][1],'no paired timebase')
    lo,hi=links[0][1],links[-1][1];a=nv[lo];b=nv[hi]
    region=nv[lo:hi+1]
    duration_ns_x2=b[1]+b[2]-a[1]-a[2]
    energy_mJ=b[4]-a[4]
    return dict(comparisons=len(links),unmatched=len(api)-len(links),utc_nonincreasing_all=reversals,
        max_skew_ms=max(abs(t) for _,_,t in links),mean_abs_skew_ms=sum(abs(t) for _,_,t in links)/len(links),
        region_samples=len(region),region_missing=b[0]-a[0]+1-len(region),
        duration_ns_x2=duration_ns_x2,energy_mJ=energy_mJ,
        mean_power_W=2e6*energy_mJ/duration_ns_x2,
        limit_deviations=sum(r[5]!=400000 or r[6]!=400000 for r in region),
        software_power_flag=sum(bool(r[14]&4) for r in region),
        other_flags_232=sum(bool(r[14]&232) for r in region),
        sensor=dist([r[7]/1000 for r in region]),temp=dist([r[10] for r in region]),
        abs_diff={s:dist([abs(v[i]-nv[j][k]/div) for v,j,_ in links]) for s,i,k,div in
                 [('sm_mhz',16,12,1),('mem_mhz',17,13,1),('temp_C',14,10,1),('avg_W',13,7,1000)]})
def pair(log,epoch,rows):
    require(all(x[2]<y[1] for x,y in zip(rows,rows[1:])) and all(x[1]<=x[2] and x[4] in (0,1) for x in rows),'API interval')
    api=[x for x in rows if x[4]==1]
    require(len(api)>=2 and all(all(type(v)==int for v in row) for row in api),'no valid API series')
    require(all(a[5]<=b[5] and a[6]<=b[6] and a[7]<=b[7] for a,b in zip(api,api[1:])),'counter reset')
    require(all(r[9]==WORK and r[8]>0 and abs(r[8]*r[10]-WORK*1000)<2*WORK for r in api),'ETA/difficulty')
    p=log.parts[-1]
    require(p['first']<=api[0][3]//B-epoch and api[-1][3]//B-epoch<=p['last']+2,'outside session')
    ok=[t+epoch for t,k,*_ in p['outcomes'] if k=='ok']
    invalid=[t+epoch for t,k,*_ in p['outcomes'] if k=='invalid']
    miss=early=outside=ambiguous=neq=bad=0;offsets=[];ages=[]
    for r in api:
        t=r[3]//B;end=(r[3]+r[2]-r[1])//B
        i=r[6];j=r[7]
        require(0<i<=len(ok),'receipt index')
        delta=r[-1]-ok[i-1];offsets.append(delta)
        ages.append(t-r[-1])
        miss+=delta!=0
        lo=bisect.bisect_left(ok,t);hi=bisect.bisect_right(ok,end)
        outside+=not lo<=i<=hi
        ambiguous+=lo!=hi
        early+=i<lo
        neq+=i!=bisect.bisect_right(ok,t)
        bad+=not bisect.bisect_left(invalid,t)<=j<=bisect.bisect_right(invalid,end)
    first=api[0];last=api[-1]
    d=last[1]-first[1];delta=last[6]-first[6]
    mean_hps=sum(a[8]*(b[1]-a[1]) for a,b in zip(api,api[1:]))/d
    verification=dict(last_share_differences=miss,last_share_offset_s=dist(offsets),counter_outside_request_second=outside,
        lower_than_start=early,invalid_disagreement=bad,same_second_possible=ambiguous,
        inclusive_end_differences=neq,log_span_seconds=last[3]//B-first[3]//B,
        log_between_utc_endpoints=bisect.bisect_right(ok,last[3]//B)-bisect.bisect_right(ok,first[3]//B))
    metrics=dict(valid=len(api),failures=len(rows)-len(api),skipped=rows[-1][0]+1-len(rows),
        monotonic_ns=d,utc_drift_ms=(last[3]-first[3]-d)/1e6,
        max_interval_ms=max(y[1]-x[1] for x,y in zip(api,api[1:]))/1e6,
        request_ms=dist([(x[2]-x[1])/1e6 for x in api]),
        fee_basis_points=sorted({r[12] for r in api}),offline_samples=sum(not x[19] for x in api),
        accepted_delta=delta,invalid_delta=last[7]-first[7],effective_th=rate(delta,d/B),
        estimated_display_th=mean_hps/1e12,api_rate_th=dist([v[8]/1e12 for v in api]),
        response_ms=dist([v[18] for v in api]),age_s=dist(ages),match=verification)
    return metrics,api
def evaluate(log,epoch,trace,power,method):
    r,api=pair(log,epoch,table(trace,FIELDS))
    meta=json.loads(Path(method).read_bytes())
    require(meta['step_ns']==B and type(meta['utc_origin_ns']) is int,'power timing')
    r['power_pair']=align(api,table(power,NVML),meta['utc_origin_ns'])
    return r
if __name__=='__main__':
    log=Log(read(sys.argv[1]))
    r=evaluate(log,int(sys.argv[2]),*sys.argv[3:6])
    Path(sys.argv[6]).write_bytes(json.dumps(r,indent=2,allow_nan=False).encode())
    print('Requests, valid and missed',r['valid'],r['failures'],r['skipped'])
    print('Receipt checks',r['match'])
    print('Paired samples, W, deviations',*[r['power_pair'][k] for k in ('comparisons','mean_power_W','limit_deviations')])
