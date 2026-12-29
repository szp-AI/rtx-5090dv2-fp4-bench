"""One longest clock64 interval per SM, never sum overlapping warp durations.
Conditional arithmetic only. No control of GPU hardware or program launches.
"""
from pathlib import Path
from collections import defaultdict
import sys,argparse,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import OPS,GOAL,NS,need,read,cut,sha,save,encode,number
import warp_summary as w
SM=w.SM
def longest(intervals):
    spans={}
    for first,last,a,b,cycles in intervals:
        need(all(number(x) for x in (first,last,a,b,cycles)) and first==last<65536 and
             0<=a<b<2*NS and 0<cycles<2**63,'device clocks')
        spans[first]=max(cycles,spans.get(first,0))
    need(0<len(spans)<=SM,'device width')
    return [len(spans),min(spans.values()),max(spans.values()),sum(spans.values())]
def capture(folder):
    import client_watch
    doc=read(folder/'markers.json.gz');blob=cut(folder/'warps.bin.gz')
    q=w.audit(folder)
    client_watch.audit(doc)
    arms=read(root/'warp_compile.json')
    rows=defaultdict(list)
    ref=defaultdict(list)
    iterator=0
    for r,(phase,index,name) in zip(doc['rows'],w.layout(),strict=True):
        paired=phase in ('forward','reverse')
        if name.endswith('_m'):
            count=arms[name]['warps']*w.REC.size
            trace=blob[iterator:iterator+count];iterator+=count
            need(sha(trace)==r['digest'],'marker evidence')
            tag=name[:-2]
            if not paired:continue
            sample=q['cases'][tag]['per_launch'][len(rows[tag])]
            if not sample['valid']:
                rows[tag].append(None)
                continue
            widths=longest(w.REC.iter_unpack(trace))
            need(widths[0]==sample['observed_sms'],'SM count')
            rows[tag].append([r['event'],sample['span_ns'],sample['union_sm_ns'],*widths])
        elif paired:ref[name].append(r['event'])
    need(iterator==len(blob),'marker length')
    return dict(format='clock64-observed-1',reported_peak_mhz=max(s['clock'] for s in doc['samples']),
        fields='event_ns span_ns union_sm_ns count min_cycles max_cycles sum_longest_cycles'.split(),
        cases={k:dict(control_ns=ref[k],markers=rows[k]) for k in w.TAGS},device_pass=None)
def compute(case,peak):
    ref,v=case['control_ns'],case['markers']
    need(len(v)==len(ref)==8 and all(number(e) and 0<e<NS for e in ref),'trial count')
    good=[r for r in v if r is not None]
    for row in good:
        event,span,occupied,units,low,high,total=row
        need(all(number(x) for x in row) and 0<event<NS and 0<span<2*NS and 100*span<=105*event and
             0<units<=SM and 0<occupied<=units*span and 0<low<=high and
             low*(units-1)+high<=total<=high*(units-1)+low and (units>1 or low==high),'record')
    out=dict(valid=len(good),control_tops=len(ref)*OPS/(1000*sum(ref)))
    if len(good)!=8:return out
    event,span,area,n,lo,hi,cycles=list(map(sum,zip(*good)))
    # Clock reads don't have to be aligned across SMs. Within an SM the longest
    # observed interval cannot exceed the enclosing nonwrapping cycle interval.
    per_cycle=len(v)*OPS/cycles
    out.update(marked_tops=len(v)*OPS/(1000*event),measurement_cost_pct=100*(event/sum(ref)-1),
       observed_fraction=area/(span*SM),no_unmarked_gaps_tops=len(v)*OPS*SM/(1000*area),
       min_units=min(x[3] for x in good),upper_logical_operations_per_observed_cycle=per_cycle,
       conditional_mhz_needed=GOAL*1e6/(SM*per_cycle),
       conditional_tops_at_sample_peak=SM*per_cycle*peak/1e6)
    return out
def verify(doc):
    need(doc['format']=='clock64-observed-1' and doc['device_pass'] is None and set(doc['cases'])==set(w.TAGS)
         and doc['fields']=='event_ns span_ns union_sm_ns count min_cycles max_cycles sum_longest_cycles'.split(),'layout')
    peak=doc['reported_peak_mhz']
    need(number(peak) and 0<peak<10000,'frequency')
    return {k:compute(doc['cases'][k],peak) for k in w.TAGS}
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--source',type=Path);args=a.parse_args()
    path=root/'warp_cycles.json'
    if args.source:
        doc=capture(args.source);verify(doc)
        if not path.exists():save(path,doc,False)
        need(encode(doc)==encode(read(path)),'clock summary')
    print(json.dumps(verify(read(path)),indent=2,allow_nan=False))
