"""Sliding energy ranges and counter consistency on one verified device run.

An energy read lies anywhere between function entry and return. No interpolation,
fixed sample period or overlap-free assumption for separate NVML calls. Bounds
refer to the cumulative driver counter, without a claim of meter accuracy.
"""
from pathlib import Path
from bisect import bisect_right,bisect_left
import sys,argparse,json,math
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import read,save,need,number,sha,encode,NS
import policy_meter,contiguous,clock_consistency
WIDTHS=(1,10,60,300,1800)
TAG='sliding-energy/1'
def sweep(data,start,stop,w):
    need(number(start) and number(stop) and number(w) and w>0 and start+w<=stop,'width')
    # Use the full start-to-return evidence for a positive watt reading.
    a,b,c,t,u,p=map(list,zip(*data))
    need(all(number(x) for x in a+b+c+t+u) and all(type(x) is bool for x in p) and
        all(y<=x<=z<=h for x,z,y,h in zip(a,b,t,u)) and all(j<k for j,k in zip(u,t[1:])) and
        c==sorted(c) and b[0]<=start and stop<=a[-1],'ordered observations')
    before=[l for l,h in zip(t,p) if h];after=[l for l,h in zip(u,p) if h]
    # At integer t, a read is certainly after t iff its entry is >= t,
    # and certainly before t iff its return is <= t. Between these change
    # points each index is constant, even when the two endpoints coincide.
    cuts={start,stop-w}
    for aa,bb,_,x,y,z in data:
        for q in [aa+1,bb,aa+1-w,bb-w,x+1,y-w]:
            if start<q<stop-w:cuts.add(q)
    lo=hi=count=None
    for l in cuts:
        r=l+w
        l0=bisect_right(b,l)-1;l1=bisect_left(a,l)
        r0=bisect_right(b,r)-1;r1=bisect_left(a,r)
        need(0<=l0<=l1<=r1<len(c) and l0<=r0<=r1,'coverage')
        lower=max(0,c[r0]-c[l1]);upper=c[r1]-c[l0]
        contained=max(0,bisect_right(after,r)-bisect_left(before,l))
        lo=lower if lo is None else min(lo,lower)
        hi=upper if hi is None else max(hi,upper)
        count=contained if count is None else min(count,contained)
    return dict(width_ns=w,lower_mJ=lo,upper_mJ=hi,least_positive_readings=count)
def capture(d):
    need(d['complete'] is True and d['mode'] in ('duration','pilot') and d['attempted_gpu'] is True,
         'requires complete hardware run')
    observations=d['samples']
    start=d['origin_ns'];stop=start+d['elapsed_ns']
    vals=[(v['e0_ns'],v['e1_ns'],v['delta_mJ'],v['start_ns'],v['sample_ns'],v['W']>0)
          for v in observations]
    sample=[v for v in observations if v['start_ns']>=start and v['sample_ns']<=stop]
    need(sample and all(v['limit']==v['enforced']==400 and math.isfinite(v['W']) and 0<=v['W']<2000
                        for v in sample),'device evidence')
    at=[v for v in sample if v['flags']&4]
    raw=[round(v['W']*1000) for v in sample]
    need(all(abs(v['W']*1000-z)<1e-4 for v,z in zip(sample,raw)),'integer watts')
    return dict(schema=TAG,source=sha(encode(d)),elapsed_ns=stop-start,
        endpoints=sweep(vals,start,stop,stop-start),policy=clock_consistency.tighten(d,policy_meter.audit(d)),inside=len(sample),sampled_sw_limit=len(at),
        flagged_below_400=sum(v['W']<400 for v in at),watt_mW=[min(raw),max(raw)],
        windows=[sweep(vals,start,stop,k*NS) for k in WIDTHS if k*NS<=stop-start])
def verify(result,record):
    rate=contiguous.check(record)
    need(rate['mode']=='duration' and result['source']==record['artifact'] and
         result['schema']==TAG and result['elapsed_ns']==record['elapsed_ns'],'source binding')
    n,flags,below=[result[k] for k in ('inside','sampled_sw_limit','flagged_below_400')]
    low,high=result['watt_mW']
    need(all(number(v) for v in (n,flags,below,low,high)) and
         0<=below<=flags<=n and n+1==record['power']['n'] and
         flags<=record['power']['power_flag']<=flags+1 and 0<=low<=high<2000000 and
         (high>=400000 or below==flags) and (low<400000 or below==0),'counts')
    policy=result['policy']
    clock_consistency.check(policy)
    need(all(number(policy[k]) and policy[k]<NS for k in ('extra_ns','omitted_ns')) and
         set(policy['fields'])=={'sw_power','sw_thermal'},'clock query timing')
    for name,r in policy['fields'].items():
        need(r['state'] in ('reported','unavailable','inconsistent'),'counter status')
        if r['state']=='reported':
            i,j,x,y=[r[k] for k in ('inner_ns','outer_ns','inner_reference_us','outer_reference_us')]
            need(all(number(k) for k in (i,j,x,y)) and i<=j and x<=y and
                 j<=1000*y+1_000_000 and i<=1000*x+1_000_000 and
                 result['elapsed_ns']-policy['omitted_ns']-1_000_000<=x*1000<=result['elapsed_ns']+1_000_000 and
                 result['elapsed_ns']-1_000_000<=y*1000<=result['elapsed_ns']+policy['extra_ns']+1_000_000,
                 'counter arithmetic')
        else:need(set(r)=={'state'},'unavailable counter')
    need(len(result['windows'])==len(WIDTHS),'width count')
    wall=result['endpoints']
    need(all(number(wall[k]) for k in ('lower_mJ','upper_mJ','least_positive_readings')) and
         wall['width_ns']==result['elapsed_ns'] and wall['least_positive_readings']<=n and
         wall['lower_mJ']<=record['power']['energy_mJ']<=wall['upper_mJ'],'wall energy')
    out=[];last=[0,0,0]
    for k,q in zip(WIDTHS,result['windows']):
        current=[q[j] for j in ('lower_mJ','upper_mJ','least_positive_readings')]
        a,b,p=current
        need(all(number(x) and x>=y for x,y in zip(current,last)) and
            q['width_ns']==k*NS and a<=b<=wall['upper_mJ'] and a<=wall['lower_mJ'] and p<=wall['least_positive_readings'],'window')
        out.append(dict(seconds=k,mean_W=[a/(1000*k),b/(1000*k)],min_positive=p,progress=a>0 and p>0))
        last=current
    state=policy['fields']['sw_power']
    indication=bool(flags and state['state']=='reported' and state['outer_ns']==0)
    return dict(observations=n,flagged=flags,below=below,range_W=[low/1000,high/1000],
       policy=policy,flag_without_counter_progress=indication,windows=out)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path)
    p.add_argument('--pilot',type=Path);a=p.parse_args()
    if a.pilot:
        d=read(a.pilot/'run.json.gz');need(d['mode']=='pilot' and not a.source,'pilot only')
        print(json.dumps(capture(d),allow_nan=False));sys.exit()
    f=root/'energy_sweep.json';record=read(root/'gpu_run.json')
    if a.source:
        result=capture(read(a.source/'run.json.gz'))
        verify(result,record)
        if not f.exists():save(f,result,False)
        need(encode(result)==encode(read(f)),'mismatch')
    print(json.dumps(verify(read(f),record),indent=2,allow_nan=False))

