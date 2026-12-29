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
RADIUS=750_000_000
CLOCK_STEP=50_000_000
def chronology(rows,wall,mono):
    cuts=[];sequence=[0]
    for k,(x,y) in enumerate(zip(rows,rows[1:]),1):
        dt=y[mono]-x[mono];change=y[wall]-x[wall]
        require(dt>0,'nonpositive interval')
        if change<=0 or abs(change-dt)>CLOCK_STEP:cuts.append(k)
        sequence.append(len(cuts))
    return sequence,cuts
def digest_values(rows):
    import hashlib
    h=hashlib.sha256()
    for row in rows:
        h.update((','.join(str(v) if v is not None else '' for v in row)+'\n').encode('ascii'))
    return h.hexdigest()
def limits(nv):
    require(len(nv)>0,'no samples')
    a,b=nv[0],nv[-1];d=b[1]+b[2]-a[1]-a[2];energy=b[4]-a[4]
    return dict(first=a[0],last=b[0],samples=len(nv),missing=b[0]-a[0]+1-len(nv),
        max_gap_ns=max((q[2]-p[1] for p,q in zip(nv,nv[1:])),default=0),
        limit_deviations=sum(v[5]!=400000 or v[6]!=400000 for v in nv),
        software_power_flag=sum(bool(v[14]&4) for v in nv),
        other_flags_232=sum(bool(v[14]&232) for v in nv),duration_ns_x2=d,
        energy_mJ=energy,mean_power_W=energy*2e6/d if d else None)
def align(api,nv,origin):
    require(len(nv)>=2 and len(api)>=2 and type(origin) is int,'power scope')
    require(all(len(v)==16 and all(type(i) is int and i>=0 for i in v) and
                v[1]<=v[2]<=v[3] and v[11]<=100 and v[10]<200 for v in nv),'power samples')
    require(all(x[0]<y[0] and x[3]<y[1] and x[4]<=y[4] for x,y in zip(nv,nv[1:])),'energy order')
    require(all(len(r)==21 and all(type(x) is int for x in r[:5]) and r[4] in (0,1)
        and 0<=r[1]<=r[2] and r[3]>=0 for r in api),'API samples')
    require(all(x[0]<y[0] and x[2]<y[1] for x,y in zip(api,api[1:])),'API order')
    # Whole-source limit coverage cannot be narrowed by choice of a time match.
    whole=limits(nv)
    epoch,cuts=chronology(nv,15,3);remote,breaks=chronology(api,3,1)
    utc=[origin+v[15] for v in nv]
    spans=list(zip([0]+cuts,cuts+[len(nv)]))
    reasons=dict(bad_request=0,no_neighbor=0,ambiguous_clock=0,tied=0,reused_or_earlier=0)
    links=[];groups=[];seen=-1;all_lo=len(nv);all_hi=-1
    for x,v in enumerate(api):
        t=v[3]+(v[2]-v[1])//2
        # Only binary-search monotone segments. Keep the entire set of plausible
        # samples for the outer envelope, even for ambiguous or failed requests.
        cand=[]
        for l,h in spans:
            left=bisect.bisect_left(utc,t-RADIUS,l,h);right=bisect.bisect_right(utc,t+RADIUS,l,h)
            if left<right:
                all_lo=min(all_lo,left);all_hi=max(all_hi,right-1)
                cand.extend(range(left,right))
        if not v[4]:reasons['bad_request']+=1;continue
        if not cand:reasons['no_neighbor']+=1;continue
        if epoch[cand[0]]!=epoch[cand[-1]]:reasons['ambiguous_clock']+=1;continue
        skew=min(abs(utc[k]-t) for k in cand)
        best=[j for j in cand if abs(utc[j]-t)==skew]
        if len(best)>1:reasons['tied']+=1;continue
        j=best[0]
        if j<=seen:reasons['reused_or_earlier']+=1;continue
        new_run=not links
        if links:
            prev,m,_=links[-1]
            new_run=(x!=prev+1 or v[0]!=api[prev][0]+1 or epoch[j]!=epoch[m] or remote[x]!=remote[prev]
                or nv[j][0]-nv[m][0]!=j-m)
        if new_run:groups.append([])
        links.append((x,j,t-utc[j]));groups[-1].append(j)
        seen=j
    blocks=[limits(nv[g[0]:g[-1]+1]) for g in groups]
    outer=limits(nv[max(0,all_lo-1):all_hi+2]) if all_hi>=0 else None
    api_gap=max(y[2]-x[1] for x,y in zip(api,api[1:]))
    continuous=(api_gap<10*B and len(blocks)==1 and len(links)==len(api) and not blocks[0]['missing']
        and outer and not outer['missing'] and outer['max_gap_ns']<2*B and epoch[max(0,all_lo-1)]==epoch[min(len(nv)-1,all_hi+1)])
    valid=bool(continuous)
    active=blocks[0] if valid else None
    require(sum(reasons.values())+len(links)==len(api),'all requests accounted')
    return dict(version=3,api_gap_bound_ns=api_gap,comparisons=len(links),unmatched=len(api)-len(links),excluded=reasons,
       sample_hash=digest_values(nv),api_hash=digest_values(api),links_hash=digest_values(links),
       utc_nonincreasing_all=sum(b<=a for a,b in zip(utc,utc[1:])),clock_cuts=cuts,api_cuts=breaks,
       max_skew_ms=max((abs(t)*1e-6 for _,_,t in links),default=None),
       mean_abs_skew_ms=sum(abs(t) for _,_,t in links)/len(links)/1e6 if links else None,
       whole=whole,candidate_envelope=outer,blocks=blocks,continuous_pairing=valid,
       aligned_samples_at_400W=valid and whole['max_gap_ns']<2*B and not whole['missing'] and not whole['limit_deviations'] and nv[0][0]==api[0][0]==0,
       limit_deviations=whole['limit_deviations'],mean_power_W=active['mean_power_W'] if active else None,
       sensor=dist([r[7]/1000 for r in nv]),temp=dist([r[10] for r in nv]),
       abs_diff={s:dist([abs(api[x][i]-nv[j][k]/div) for x,j,_ in links]) for s,i,k,div in
          [('sm_mhz',16,12,1),('mem_mhz',17,13,1),('temp_C',14,10,1),('avg_W',13,7,1000)]})
def pair(log,epoch,rows):
    require(all(x[2]<y[1] for x,y in zip(rows,rows[1:])) and all(x[1]<=x[2] and x[4] in (0,1) for x in rows),'API interval')
    api=[x for x in rows if x[4]==1]
    require(len(api)>=2 and all(all(type(v)==int for v in row) for row in api),'no valid API series')
    require(all(a[5]<=b[5] and a[6]<=b[6] and a[7]<=b[7] for a,b in zip(api,api[1:])),'counter reset')
    require(all(r[9]==WORK and r[8]>0 and abs(r[8]*r[10]-WORK*1000)<2*WORK for r in api),'ETA/difficulty')
    # The read-only API sampler may have ended before a restart of the miner.
    # Match the entire valid trace, never stitch reset counters across sessions.
    left=min(x[3]//B-epoch for x in api)
    right=max(x[3]//B-epoch for x in api)
    matches=[part for part in log.parts if part['first']<=left and right<=part['last']+2]
    require(len(matches)==1,'no unique session for API samples')
    p=matches[0]
    ok=[t+epoch for t,k,*_ in p['outcomes'] if k=='ok']
    invalid=[t+epoch for t,k,*_ in p['outcomes'] if k=='invalid']
    joint=[0]
    for _,k,*_ in p['outcomes']:
        if k in ('ok','invalid'):joint.append(joint[-1]+int(k=='ok'))
    miss=early=outside=ambiguous=neq=bad=0;offsets=[];ages=[]
    for r in api:
        t=r[3]//B;end=(r[3]+r[2]-r[1])//B
        i=r[6];j=r[7]
        require(0<i<=len(ok),'receipt index')
        require(0<=j<=len(invalid) and joint[i+j]==i,'API counters incompatible with log order')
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
    import fixed_time as schedule
    token=schedule.require_plan(log.binding,epoch,*schedule.OFFSETS)
    raw=table(trace,FIELDS)
    r,api=pair(log,epoch,raw)
    r.update(plan=schedule.plan_fields(token),source_hash=log.binding['source_hash'])
    content=Path(method).read_bytes();meta=json.loads(content)
    require(meta['step_ns']==B and type(meta['utc_origin_ns']) is int and meta['utc_origin_ns']>0
            and type(meta['duration']) is int and meta['duration']>0,'power timing')
    nv=table(power,NVML)
    require(nv[-1][0]<=meta['duration'] and nv[0][4]==0,'source extent')
    import hashlib
    r['power_pair']=align(raw,nv,meta['utc_origin_ns'])
    r['power_capture']=dict(method_sha=hashlib.sha256(content).hexdigest(),
           planned_intervals=meta['duration'],last_observed=nv[-1][0],
           full_sequence=nv[0][0]==0 and len(nv)==meta['duration']+1)
    return r
if __name__=='__main__':
    log=Log(read(sys.argv[1]))
    r=evaluate(log,int(sys.argv[2]),*sys.argv[3:6])
    Path(sys.argv[6]).write_bytes(json.dumps(r,indent=2,allow_nan=False).encode())
    print('Requests, valid and missed',r['valid'],r['failures'],r['skipped'])
    print('Receipt checks',r['match'])
    print('Paired samples, W, deviations',*[r['power_pair'][k] for k in ('comparisons','mean_power_W','limit_deviations')])
