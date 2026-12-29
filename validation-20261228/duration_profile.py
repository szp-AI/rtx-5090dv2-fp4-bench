"""Reconcile sustained sparse FP4 completions with event times and board samples.

The device serializes the compute stream. Upload, readback, CPU checks and kernel
execution overlap. Event durations are indexed by the completion of verification,
not by an estimated GPU timestamp. No additive accounting across those streams.
"""
from pathlib import Path
import sys,json,math,argparse
from bisect import bisect_right,bisect_left
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import client_watch,contiguous
from stream_protocol import read,encode,sha,need,number,OPS,NS,WORDS,DURATION,GOAL,tops,save
MINUTE=60*NS
COLUMNS='launches sum_event_ns fastest_ns slowest_ns total_encode_ns total_compare_ns observations sm_mhz_sum thermal_max_C software_limit_count min_energy_mJ max_energy_mJ'.split()
def energy_brackets(samples,boundaries):
    aa=[t['e0_ns'] for t in samples]
    bb=[t['e1_ns'] for t in samples]
    energy=[t['delta_mJ'] for t in samples]
    need(len(aa)>2 and all(0<=l<=r for l,r in zip(aa,bb)) and all(u<v for u,v in zip(bb,aa[1:]))
         and energy==sorted(energy),'monotone sampling intervals')
    out=[]
    for t in boundaries:
        lo=bisect_right(bb,t)-1
        hi=bisect_left(aa,t)
        need(0<=lo<=hi<len(aa) and bb[hi]-aa[lo]<2*NS,'unobserved endpoint')
        out.append((energy[lo],energy[hi]))
    return out
def difference(a,b):
    need(a[0]<=a[1]<=b[0]<=b[1],'counter order')
    return [b[0]-a[1],b[1]-a[0]]
def summarize(traces,energy):
    t=[row[8] for row in traces]
    need(bool(t),'empty bin')
    return [len(t),sum(t),min(t),max(t),sum(r[1]-r[0] for r in traces),
            sum(r[5]-r[4] for r in traces),len(energy),sum(s['clock'] for s in energy),
            max(v['C'] for v in energy),sum(bool(s['flags']&4) for s in energy)]
def derive(d,rows,record):
    ref=contiguous.check(record)
    need(ref['mode']=='duration' and d['complete'] is True and sha(encode(d))==record['artifact']
         and sha(encode(rows))==d['times_sha256']==record['times'],'independent raw binding')
    duration=d['elapsed_ns'];origin=d['origin_ns']
    samples=d['samples'];done=[row[6] for row in rows]
    need(done==sorted(done) and done[-1]<=duration,'completion order')
    ticks=[origin+j*MINUTE for j in range(31)]
    status=client_watch.audit(d)
    edges=energy_brackets(samples,ticks+[origin+duration])
    groups=[];last=0
    for j in range(30):
        stop=bisect_right(done,ticks[j+1]-origin)
        # Only observations with a complete sensor query inside the minute.
        values=[v for v in samples if v['e1_ns']>=ticks[j] and v['sample_ns']<=ticks[j+1]]
        groups.append(summarize(rows[last:stop],values)+difference(edges[j],edges[j+1]))
        last=stop
    tail=rows[last:]
    return dict(schema=1,source=record['artifact'],columns=COLUMNS,minutes=groups,
                last_launches=len(tail),last_kernel_ns=sum(v[8] for v in tail),
                fastest_ns=min(q[8] for q in rows),slowest_ns=max(q[8] for q in rows),
                energy_mJ=difference(edges[0],edges[-1]),minute_energy_mJ=difference(edges[0],edges[30]),
                client_audit=status)
def extract(row):
    need(len(row)==len(COLUMNS) and all(number(v) for v in row),'minute fields')
    n,e,low,high,pack,cmp,obs,mhz,c,flags,a,b=row
    need(n>0 and 0<low<=high<NS and low*n<=e<=high*n and
         0<pack<2*MINUTE and 0<cmp<2*MINUTE and 0<obs and flags<=obs and
         0<mhz<10000*obs and c<63 and 0<a<=b,'minute data')
    return dict(launches=n,kernel_ns=e,full_tops=tops(n,MINUTE),event_tops=tops(n,e),
         sampled_mhz=mhz/obs,limit_samples_pct=flags*100/obs,peak_C=c,mean_W=[v/60000 for v in [a,b]])
def summary(doc,record):
    result=contiguous.check(record)
    need(result['mode']=='duration' and doc['schema']==1 and doc['columns']==COLUMNS and
         doc['source']==record['artifact'] and len(doc['minutes'])==30,'reference')
    a=doc['client_audit']
    need(a['method']==client_watch.POLICY and a['interpreter_gpu_hits']==0 and
         all(number(v) for k,v in a.items() if k!='method') and
         a['checks']>=record['power']['n'] and a['checks']>=a['samples_with_background_interpreter'],'device clients')
    rows=doc['minutes']
    data=[extract(r) for r in rows]
    rest=doc['last_launches'];last=doc['last_kernel_ns']
    need(number(rest) and number(last) and number(doc['fastest_ns']) and number(doc['slowest_ns']) and
         0<doc['fastest_ns']<=min(r[2] for r in rows) and max(r[3] for r in rows)<=doc['slowest_ns']<NS and
         rest*doc['fastest_ns']<=last<=rest*doc['slowest_ns'],'trailing observations')
    need([v['launches'] for v in data]+[rest]==record['minutes'] and
         sum(v['kernel_ns'] for v in data)+last==record['aggregate_kernel_ns'],'long totals')
    for k in ('energy_mJ','minute_energy_mJ'):
        lo,hi=doc[k]
        need(number(lo) and number(hi) and 0<lo<=hi,'energy range')
    e0,e1=doc['energy_mJ'];m0,m1=doc['minute_energy_mJ']
    need(sum(v[10] for v in rows)<=m0<=m1<=sum(v[11] for v in rows) and m0<=e0 and m1<=e1,'energy nesting')
    n=record['n'];elapsed=record['elapsed_ns'];events=record['aggregate_kernel_ns']
    def group(v):
        h=len(v);need(h>0,'scope')
        q=sum(x[0] for x in v);k=sum(x[1] for x in v);count=sum(x[6] for x in v)
        freq=sum(x[7] for x in v)/count
        return dict(full=tops(q,h*MINUTE),event=tops(q,k),
            sampled_mhz=freq,approx_logical_ops_per_sm_cycle=tops(q,k)*1e6/(170*freq),
            power_flag_percent=sum(x[9] for x in v)*100/count,peak_C=max(x[8] for x in v))
    before,after=group(rows[:5]),group(rows[-5:])
    return dict(first_five=before,last_five=after,first_to_last_pct=(after['full']/before['full']-1)*100,
       first_event_to_last_pct=(after['event']/before['event']-1)*100,
       measured_minute_mean_W=[m0/1800000,m1/1800000],
       full_board_kWh=[v/3.6e9 for v in (e0,e1)],full_mean_W=[v*1e6/elapsed for v in (e0,e1)],
       fastest_event_tops=tops(1,doc['fastest_ns']),min_minute_tops=min(x['full_tops'] for x in data),
       max_minute_tops=max(x['full_tops'] for x in data),count_at_goal=sum(x['full_tops']>=GOAL for x in data),
       event_fraction=events/elapsed,remaining_wall_s=(elapsed-events)/NS,
       time_saved_if_no_other_work_pct=(elapsed-events)*100/elapsed,
       work_per_shot=OPS,required_mean_ms=OPS/(GOAL*1e9),observed_wall_ms=elapsed/(n*1e6),
       observed_event_ms=events/(n*1e6),zero_remainder_gain_pct=(elapsed/events-1)*100,
       required_event_reduction_pct=(1-tops(n,events)/GOAL)*100,
       full_deficit_pct=(GOAL/tops(n,elapsed)-1)*100,achieved=result['gate'])
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path);args=parser.parse_args()
    target=root/'duration_profile.json'
    record=read(root/'gpu_run.json')
    if args.source:
        doc=derive(read(args.source/'run.json.gz'),read(args.source/'times.json.gz'),record)
        summary(doc,record)
        if not target.exists():save(target,doc,False)
        need(encode(doc)==encode(read(target)),'published observations')
    print(json.dumps(summary(read(target),record),indent=2,allow_nan=False))
