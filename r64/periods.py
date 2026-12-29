"""Aggregate PRL day bounds and separate software power intervals.
Only counts, durations and readings are exported. No host clock or job data.
"""
from pathlib import Path
from collections import Counter
from fractions import Fraction
import csv,gzip,io,json,sys
here=Path(__file__).resolve().parent
STEP=3600
DAY=24*STEP
UNIT=2**53
RATE=400*10**12
NAMES='seconds accepted stale invalid errors covered_s logged_gap_s unpaired_s reported_tenths_s'.split()
def need(q,msg):
    if not q:raise ValueError(msg)
def hourly(parts):
    left=parts[0]['reports'][0][0]
    right=parts[11]['reports'][0][0]+DAY
    need(parts[-1]['reports'][-1][0]>=right and right-left==74*STEP+129,'waiting for complete day')
    events=[(t,e) for p in parts for t,e in p['events'] if left<t<=right]
    need(all(e in {'accepted','stale','invalid','ERROR'} for _,e in events),'event type')
    hours=[]
    for start in range(left,right,STEP):
        end=min(right,start+STEP)
        c=Counter(e for t,e in events if start<t<=end)
        covered=rate=0
        for p in parts:
            for a,b in zip(p['reports'],p['reports'][1:]):
                if b[1] is None:continue
                n=max(0,min(end,b[0])-max(start,a[0]))
                covered+=n
                rate+=n*round(b[1]*10)
        gap=sum(max(0,min(end,q['a'])-max(start,p['z'])) for p,q in zip(parts,parts[1:]))
        hours.append([end-start,c['accepted'],c['stale'],c['invalid'],c['ERROR'],covered,gap,end-start-covered-gap,rate])
    return hours
def counters(raw):
    table=csv.reader(io.StringIO(raw.decode('ascii')))
    fields=next(table)
    need(fields==('index enter_ns energy_ns exit_ns delta_mJ limit_mW enforced_mW avg_mW instant_mW '
         'usage_mW C util sm_mhz mem_mhz flags wall_delta_ns').split(),'layout')
    data=[list(map(int,row)) for row in table]
    need(data[0][0]==data[0][4]==0 and 0<data[-1][0]<=84600 and all(len(row)==16 for row in data),'sampling endpoints')
    need(all(a[0]<b[0] and a[3]<b[1] and a[4]<=b[4] for a,b in zip(data,data[1:])),'time order')
    idx={row[0]:row for row in data}
    def signal(i,j):
        if i not in idx or j not in idx:return None
        a,b=idx[i],idx[j]
        return [b[4]-a[4],(b[1]-a[1])+(b[2]-a[2])]
    def count(t):
        return [len(t),sum(r[5]!=400000 or r[6]!=400000 for r in t),sum(r[11]<90 for r in t),
             sum(bool(r[14]&4) for r in t),sum(bool(r[14]&232) for r in t)]
    chunks=[[] for _ in range(47)]
    for r in data[1:]:chunks[(r[0]-1)//1800].append(r)
    last=data[-1][0]
    return dict(initial=count(data[:1]),observations=count(data),planned_index=84600,last_index=last,
        energy_mJ_span_ns_x2=signal(0,last),
        partial_span=signal(last//1800*1800,last) if last%1800 else None,
        half_hours=[[count(t),signal(i*1800,(i+1)*1800)] for i,t in enumerate(chunks)])
def local(folder):
    return dict(hour_columns=NAMES,hours=hourly(json.loads((folder/'series.json').read_bytes())),
        power=counters(gzip.decompress((folder/'monitor.csv.gz').read_bytes())),
        unit=str(UNIT),pool_reconciled=False,meter_calibrated=False)
def roll(hours):
    need(len(hours)==75,'duration')
    for j,r in enumerate(hours):
        need(type(r) is list and len(r)==len(NAMES) and all(type(n) is int and 0<=n<2**53 for n in r),'counts')
        need(r[0]==(3600 if j<74 else 129) and r[0]==sum(r[5:8]),'coverage')
        need(r[5]>0 or r[8]==0,'missing table')
    def days(items):
        t=dict(zip(NAMES,map(sum,zip(*items))))
        work=t['accepted']*UNIT
        return dict(**t,work_hashes=str(work),local_TH_s=work/t['seconds']/1e12,
            reported_TH_s=t['reported_tenths_s']/(10*t['covered_s']) if t['covered_s'] else None)
    # Each possible 24 h window is covered by a run of 25 bins.
    # Include all accepted counts in the superset, even outside the window.
    # Also try counting all outcomes and subtracting every uncovered second.
    groups=[hours[i:i+25] for i in range(51)]
    bounds=[]
    for g in groups:
        need(sum(r[0] for r in g)>=DAY,'span')
        ok=sum(r[1] for r in g)
        credit=ok+sum(r[2]+r[3] for r in g)
        den=DAY-sum(r[6]+r[7] for r in g)
        bounds.append((ok,credit,den))
    best=max(v[0] for v in bounds)
    optimistic=None
    if all(v[2]>0 for v in bounds):
        _,n,d=max(bounds,key=lambda v:Fraction(v[1],v[2]))
        optimistic=dict(credits=n,seconds=d,upper_TH_s=n*UNIT/d/1e12,below_target=n*UNIT<RATE*d)
    return dict(days=[days(hours[i:i+24]) for i in [0,24,48]],first_72h=days(hours[:72]),
        total=days(hours),cover_count=len(bounds),upper_accepted=best,upper_TH_s=best*UNIT/DAY/1e12,
        below_target=best*UNIT<RATE*DAY,favorable=optimistic)
def software(p):
    need(set(p)=={'initial','observations','energy_mJ_span_ns_x2','half_hours',
                  'planned_index','last_index','partial_span'} and len(p['half_hours'])==47,'power keys')
    end=p['last_index']; planned=p['planned_index']
    need(type(end) is type(planned) is int and 0<end<=planned==84600,'sampling range')
    bins,rem=divmod(end,1800)
    def valid(counts,limit):
        need(len(counts)==5 and all(type(x) is int and 0<=x<=counts[0]<=limit for x in counts),'power counts')
    def watts(pair):
        need(len(pair)==2 and all(type(x) is int and 0<=x<2**53 for x in pair) and pair[1]>0,'span')
        return Fraction(pair[0]*2000000,pair[1])
    valid(p['initial'],1)
    need(p['initial'][0]==1,'index zero')
    valid(p['observations'],end+1)
    total=p['initial'][:];pairs=[];rates=[]
    for i,(count,entry) in enumerate(p['half_hours']):
        size=max(0,min(1800,end-1800*i))
        valid(count,size)
        need(size==1800 or entry is None,'truncated intervals cannot count as full')
        if i==(end-1)//1800:need(count[0]>0,'last observation')
        total=[x+y for x,y in zip(total,count)]
        if entry is not None:
            need(count[0]>0,'empty period')
            pairs.append(entry);rates.append(watts(entry))
    need(total==p['observations'],'counts')
    full=p['energy_mJ_span_ns_x2']
    tail=p['partial_span']
    need(rem>0 or tail is None,'unexpected partial')
    tail_W=None
    if tail is not None:
        tail_W=float(watts(tail))
        pairs.append(tail)
    complete_sum=(len(pairs)==bins+int(rem>0))
    if total[0]==end+1:need(complete_sum,'endpoints')
    if complete_sum:need(list(map(sum,zip(*pairs)))==full,'energy telescoping')
    need(all(sum(s[k] for s in pairs)<=full[k] for k in (0,1)),'sub-interval bounds')
    return dict(n=total[0],missed=end+1-total[0],not_recorded_after_end=planned-end,finished=end==planned,
        partial_seconds=rem,partial_W=tail_W,complete_sum=complete_sum,
        changed_caps=total[1],util_below_90=total[2],
        software_cap=total[3],flag_mask_232=total[4],energy_W=float(watts(full)),periods=len(rates),
        min_W=float(min(rates)) if rates else None,max_W=float(max(rates)) if rates else None,
        periods_above_400=sum(r>400 for r in rates),calibrated=False)
def check(v):
    need(set(v)=={'hour_columns','hours','power','unit','pool_reconciled','meter_calibrated'} and
         v['unit']==str(UNIT) and v['hour_columns']==NAMES and
         v['pool_reconciled'] is v['meter_calibrated'] is False,'scope')
    return dict(prl=roll(v['hours']),nvml=software(v['power']),device_pass=None)
if __name__=='__main__':
    v=json.loads((here/'periods.json').read_bytes())
    need(len(sys.argv)==1 or len(sys.argv)==3 and sys.argv[1]=='--local','arguments')
    if len(sys.argv)==3:need(local(Path(sys.argv[2]))==v,'source totals')
    print(json.dumps(check(v),sort_keys=True,allow_nan=False))
