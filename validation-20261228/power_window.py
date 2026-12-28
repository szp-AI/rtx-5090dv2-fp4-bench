"""Independently rebase two overlapping NVML observations, using counters.
No device access. Dual-clock outer bounds account for uncertain endpoints.
Inputs are local, numeric files. Internal timestamps must be kept private.
"""
from pathlib import Path
from bisect import bisect_left,bisect_right
import json,sys,hashlib,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from prl_overlap import table,NVML,B,require,limits,chronology,digest_values
READER='e8ff2b96aa69f6765651378983805fb358351a941c5f0cffec41da8a72dfd143'
SECONDARY='d81a62060225ffd24f1f3b5fe9cfaccfceb48d6e02061514ade2d154586ffdb6'
STEPS=(B,999_713_000)
DAY=86400
# Assumptions under test, not guaranteed properties of either sensor.
LOCAL=50_000_000
PROXIMITY=750_000_000
def guard(rows,meta,step,closed=False):
    require(len(rows)>2 and meta['step_ns']==step and meta['reader_sha256']==READER and
            type(meta['utc_origin_ns']) is int and type(meta['duration']) is int and meta['duration']>=rows[-1][0],'method')
    if step==STEPS[1]:require(meta['logger_sha256']==SECONDARY,'logger')
    require(all(len(x)==16 and all(type(v) is int and v>=0 for v in x)
        and x[1]<=x[2]<=x[3] and 0<=x[1]-x[0]*step<2*B and x[11]<=100 and x[10]<150 and
        max(x[5:10])<2_000_000 and max(x[12:14])<100_000 for x in rows),'reading range')
    require(rows[0][0]==rows[0][4]==0 and all(y[0]>x[0] and y[1]>x[3] and y[4]>=x[4] for x,y in zip(rows,rows[1:])),'continuity')
    if closed:require(rows[-1][0]==meta['duration'],'recording not closed')
def walls(rows,meta):return [meta['utc_origin_ns']+x[15] for x in rows]
def calibrate(x,y,a,b):
    # c = t0_secondary - t0_primary on one machine's monotone clock.
    # Estimate c from short, unambiguous UTC neighborhoods. Do not sort
    # readings by UTC and assume that the result is in observation order.
    _,xc=chronology(x,15,3);_,yc=chronology(y,15,3)
    pieces=list(zip([0]+xc,xc+[len(x)]))
    mask={i for k in yc for i in (k-1,k)}
    offsets=[];order=-1;ambiguous=0;collisions=0
    for j,t in enumerate(b):
        if j in mask:continue
        options=[]
        for l,h in pieces:
            left=bisect_left(a,t-PROXIMITY,l,h);right=bisect_right(a,t+PROXIMITY,l,h)
            if right>left:options.append((left,right,l,h))
        if len(options)>1:ambiguous+=1
        if len(options)!=1:continue
        l,h,low,high=options[0]
        cand=[(abs(t-a[i]),i) for i in range(l,h)]
        best=min(cand)
        if sum(d==best[0] for d,i in cand)>1:ambiguous+=1;continue
        i=best[1]
        if (i==low and low) or (i==high-1 and high<len(a)):continue
        if i==order:collisions+=1;continue
        if i<order:ambiguous+=1;continue
        order=i
        offsets.append(x[i][3]-y[j][3]+t-a[i])
    require(len(offsets)>=32,'not enough usable device overlap')
    lo=max(offsets)-LOCAL;hi=min(offsets)+LOCAL
    require(lo<=hi,'inconsistent monotone origins')
    return dict(origin_lo_ns=lo,origin_hi_ns=hi,calibration_used=len(offsets),local_tolerance_ns=LOCAL,
           span_ns=max(offsets)-min(offsets),ambiguous=ambiguous,collisions=collisions,
           cuts=[len(xc),len(yc)])
def counter(x,y,lo,hi):
    # Absolute offset k = cumulative energy at B0 minus that at A0.
    # For all strictly ordered, non-overlapping energy query brackets:
    # earlier deltaA <= deltaB+k <= later deltaA. Intersect these inequalities.
    starts=[v[1] for v in x];ends=[v[2] for v in x]
    lower=[];upper=[]
    for v in y:
        i=bisect_left(ends,lo+v[1])-1
        j=bisect_right(starts,hi+v[2])
        if i>=0:lower.append(x[i][4]-v[4])
        if j<len(x):upper.append(x[j][4]-v[4])
    require(len(lower)>=32 and len(upper)>=32,'no counter overlap')
    low,high=max(lower),min(upper)
    require(0<=low<=high,'inconsistent cumulative energy or timing assumptions')
    return dict(energy_offset_lo_mJ=low,energy_offset_hi_mJ=high,
          lower_constraints=len(lower),upper_constraints=len(upper),width_mJ=high-low)
def endpoints(t,w,r):
    # Enclose the observation using samples on each side, never interpolate.
    # A local clock jump near the timestamp can make one side ambiguous.
    before=[i for i,z in enumerate(w) if z<t-LOCAL]
    after=[i for i,z in enumerate(w) if z-r[i][3]+r[i][1]>t+LOCAL]
    require(before and after and max(before)<min(after),'endpoint outside or ambiguous')
    i,j=max(before),min(after)
    require(w[j]-w[i]<4*B and r[j][2]-r[i][1]<4*B and
            all(0<w[k+1]-w[k] and abs((w[k+1]-w[k])-(r[k+1][3]-r[k][3]))<=LOCAL for k in range(i,j)),'endpoint discontinuity')
    return i,j
def physical(z):
    a=limits(z)
    a.update(min_C=min(v[10] for v in z),max_C=max(v[10] for v in z),
        min_sm=min(v[12] for v in z),max_sm=max(v[12] for v in z),
        max_gap_ns=max(q[2]-p[1] for p,q in zip(z,z[1:])),
        over400_avg=sum(v[7]>400000 for v in z),over400_instant=sum(v[8]>400000 for v in z),
        peak_average_mW=max(v[7] for v in z),peak_instant_mW=max(v[8] for v in z))
    return a
def calculate(x,y,a,b,start=None,duration=DAY):
    align=calibrate(x,y,a,b);lo=align['origin_lo_ns'];hi=align['origin_hi_ns']
    require(x[0][1]<lo and hi+y[0][2]<x[-1][1],'origin order')
    match=counter(x,y,lo,hi)
    full=[physical(x),physical(y)]
    out=dict(version=1,calibration=align,rebasing=match,whole=full,hashes=list(map(digest_values,[x,y])))
    if start is None:return out
    require(type(start) is int and type(duration) is int and duration>0,'interval')
    out['requested_anchor_ns']=str(start)
    end=start+duration*B
    l0,l1=endpoints(start,a,x);h0,h1=endpoints(end,b,y)
    require(l1<len(x)-1 and h0>0 and hi+y[0][2]<x[-1][1] and
         x[l1][2]<lo+y[0][1] and x[-1][2]<lo+y[h0][1],'window order')
    # Whole energy is measured once. The interior overlap is never added twice.
    emin=match['energy_offset_lo_mJ']+y[h0][4]-x[l1][4]
    emax=match['energy_offset_hi_mJ']+y[h1][4]-x[l0][4]
    tmin=lo+y[h0][1]-x[l1][2];tmax=hi+y[h1][2]-x[l0][1]
    require(0<emin<=emax and 0<tmin<=tmax,'energy or time range')
    bounds=dict(utc_seconds=duration,first=[l0,l1],second=[h0,h1],elapsed_ns=[tmin,tmax],energy_mJ=[emin,emax],
         mean_W=[emin*1e6/tmax,emax*1e6/tmin],board_kWh=[emin/3.6e9,emax/3.6e9])
    region=[physical(x[l0:]),physical(y[:h1+1])]
    qualifying=(duration==DAY and all(not t['missing'] and not t['limit_deviations'] and t['max_gap_ns']<2*B for t in full))
    out.update(region=region,utc_window=bounds,all_limits_sampled_400=qualifying)
    # Also insist on 86,400 elapsed seconds on QPC, independently of the NTP
    # mapping. A UTC day can be shorter or longer than that real-time interval.
    if duration==DAY:
        earlier=bisect_left([v[2] for v in y],x[l1][1]+DAY*B-hi)-1
        later=bisect_right([v[1] for v in y],x[l1][2]+DAY*B-lo)
        require(0<=earlier<later<len(y) and y[later][2]-y[earlier][1]<4*B,'monotone end')
        e0=match['energy_offset_lo_mJ']+y[earlier][4]-x[l1][4]
        e1=match['energy_offset_hi_mJ']+y[later][4]-x[l1][4]
        require(0<e0<=e1,'energy bounds')
        out['elapsed_day']=dict(left=l1,right=[earlier,later],energy_mJ=[e0,e1],
                 mean_W=[e0/(DAY*1000),e1/(DAY*1000)],board_kWh=[e0/3.6e9,e1/3.6e9])
    return out
def evaluate(base,extra,anchor):
    x,y=[table(q/'power.csv',NVML) for q in (base,extra)]
    m,n=[json.loads((q/'method.json').read_bytes()) for q in (base,extra)]
    guard(x,m,STEPS[0],anchor is not None);guard(y,n,STEPS[1],anchor is not None)
    return calculate(x,y,walls(x,m),walls(y,n),anchor)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('first',type=Path);p.add_argument('second',type=Path)
    p.add_argument('--unix-second',type=int);p.add_argument('--out',type=Path)
    args=p.parse_args()
    z=evaluate(args.first,args.second,None if args.unix_second is None else args.unix_second*B)
    for key in ['calibration','rebasing','utc_window','elapsed_day','all_limits_sampled_400']:
        if key in z:print(key,z[key])
    print('sensor counts, limit deviations',[(t['samples'],t['limit_deviations']) for t in z['whole']])
    if args.out:
        with args.out.open('xb') as f:f.write(json.dumps(z,sort_keys=True,allow_nan=False,separators=(',',':')).encode())
