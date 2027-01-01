"""Summarize CPU-only rotation controls with no absolute clocks or per-call records in the report."""
from pathlib import Path
from itertools import accumulate
import sys
HERE=Path(__file__).resolve().parent
PUB=HERE if (HERE/'rot_order.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(PUB)]
import rot_order as order,rot_margin as held
from stream_protocol import encode,need,sha,read
def pack(file):
    data=read(file)
    need(encode(data)==file.read_bytes(),'canonical data')
    return data
def ceil(n,d):
    return (n+d-1)//d
def costs(base,mode,raw,budget):
    model=base/('rot_memory_'+mode+'.json')
    trial=base/'rot_trial.json'
    f=raw/('cost-'+mode+'.json')
    d=pack(f)
    series=d['durations_ns']
    need(d==dict(schema='rot-cpu-cost-1',timed='rot_copy.init',mode=mode,
                 model=sha(model.read_bytes()),code=sha((base/'rot_dispatch.py').read_bytes()),
                 trial=sha(trial.read_bytes()),durations_ns=series),'same dispatch')
    simulation=pack(model)
    tags=order.possible(mode)
    need(set(series)==set(tags)==set(simulation['cases']) and simulation['gpu_runs']==0,'all candidates')
    limits=held.limits(mode)
    ceiling=[0]*len(limits)
    a=[]
    for k in tags:
        cells=series[k]
        seq=list(order.samples(mode,k))
        ends=list(accumulate((r[-1] for r in seq),initial=0))
        need(type(cells) is list and len(cells)==ends[-1]==simulation['cases'][k]['jobs'] and
             all(type(x)is int and 0<x<10**9 for x in cells),'one duration per return')
        a.extend(cells)
        amounts=list(accumulate(cells,initial=0))
        for i,q in enumerate(limits):
            l=ends[q['first']]
            r=ends[q['stop']]
            ceiling[i]=max(ceiling[i],ceil(amounts[r]-amounts[l],(r-l)*1000))
    a.sort()
    minimum=min(group[1]['ns_per_return'][0] for group in budget['plans'][mode].values())//1000
    need(all(u[1]['candidate_extra_ns']==4000000 for u in budget['plans'][mode].values()),'stress scenario')
    return dict(model=d['model'],durations_sha256=sha(f.read_bytes()),candidates=len(tags),
                returns=len(a),bytes=len(a)*(4177920*4+32768),sum_ceil_ms=ceil(sum(a),10**6),
                mean_ceil_us=ceil(sum(a),1000*len(a)),
                p50_p95_p99_max_ceil_us=[ceil(a[ceil(p*len(a),100)-1],1000)for p in (50,95,99,100)],
                over_1_2_3_4_ms=[sum(x>1000000*j for x in a)for j in range(1,5)],
                max_mean_per_span_ceil_us=ceiling,budget_floor_us=minimum,
                stress_slack_floor_us=minimum-max(ceiling))
def report(base,raw):
    budget=pack(HERE/'rot_budget.json')
    need(budget['reserve_ns']==3*10**9 and budget['simulation'] is True,'budget assumptions')
    return dict(schema='rotation-host-only-1',gpu_measurement=None,operation='rot_copy.init',
        dispatch=sha((base/'rot_dispatch.py').read_bytes()),trial=sha((base/'rot_trial.json').read_bytes()),
        budget=sha((HERE/'rot_budget.json').read_bytes()),modes={m:costs(base,m,raw,budget)for m in order.MODE})
if __name__=='__main__':
    args=sys.argv[1:]
    need(len(args) in (2,3) and args[2:] in ([],['--freeze']),'model folder and private cost folder')
    data=report(*map(Path,args[:2]))
    result=HERE/'rot_cost.json'
    if args[2:]:
        with result.open('xb')as f:f.write(encode(data))
    need(result.read_bytes()==encode(data),'host coverage')
    for m,x in data['modes'].items():print(m,x['returns'],x['p50_p95_p99_max_ceil_us'],
                    x['max_mean_per_span_ceil_us'],x['stress_slack_floor_us'])
