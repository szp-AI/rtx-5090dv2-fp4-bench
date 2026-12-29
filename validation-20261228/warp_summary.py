"""Per-SM timing envelopes, for diagnostics only. Standard library only."""
from pathlib import Path
from collections import Counter,defaultdict
from statistics import median
import sys,struct
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import *
from warp_build import TAGS
import stream_meter
SM=170
REC=struct.Struct('<IIQQQ')
def union(intervals):
    last=-1;covered=0;mass=0;peak=0;active=0;prev=0
    turns=[]
    for a,b in intervals:
        need(0<=a<b,'warp interval')
        turns.extend([(a,1),(b,-1)])
    for t,d in sorted(turns):
        if active:covered+=t-prev
        mass+=active*(t-prev)
        active+=d;peak=max(peak,active);prev=t
    need(not active and mass==sum(b-a for a,b in intervals),'integral')
    return covered,mass,peak
def layout():
    for key in TAGS:yield ('layout',0,key)
    for key in TAGS:yield ('layout',0,key+'_m')
    for key in reversed(TAGS):yield ('warm',1,key+'_m')
    for key in reversed(TAGS):yield ('warm',1,key)
    for i in range(4):
        v=TAGS[i:]+TAGS[:i]
        for reverse in (False,True):
            q=[k for tag in v for k in (tag,tag+'_m')]
            for t in (q[::-1] if reverse else q):yield ('reverse' if reverse else 'forward',4+i,t)
def one(data,n,cap,event):
    need(len(data)==n*REC.size and n%SM==0 and 0<cap<=48,'raw geometry')
    groups=defaultdict(list);mhz=[];times=[];migration=invalid=0
    for sm,final,a,b,delta in REC.iter_unpack(data):
        if sm!=final:migration+=1
        if a>=b or b>=2*NS or not delta:invalid+=1
        if b>a:mhz.append(1000*delta/(b-a))
        groups[sm].append((a,b))
        times.append((a,b))
    low=min(t[0] for t in times);high=max(t[1] for t in times)
    need(low==0,'time origin')
    basic=dict(warps=n,observed_sms=len(groups),changed_sm=migration,invalid=invalid,
                nominal_capacity=cap,valid=False,span_ns=high,span_per_event=high/event)
    if migration or invalid or not 0<len(groups)<=SM or high>event*1.05:return basic
    union_data=[union(w) for w in groups.values()]
    occupied=sum(z[0] for z in union_data);mass=sum(z[1] for z in union_data)
    count_peak=max(z[2] for z in union_data)
    need(0<occupied<=SM*high and occupied<=mass,'coverage')
    starts=[min(a for a,b in w) for w in groups.values()]
    ends=[max(b for a,b in w) for w in groups.values()]
    basic.update(union_sm_ns=occupied,warp_ns=mass,peak_overlapping=count_peak,
          average_overlapping=mass/(SM*high),minimum_warps_per_used_sm=min(map(len,groups.values())),
          maximum_warps_per_used_sm=max(map(len,groups.values())),envelope_fill=occupied/(SM*high),
          start_range_ns=max(starts)-min(starts),finish_range_ns=max(ends)-min(ends),
          median_clock_mhz=median(mhz),valid=True,
          span_tops=OPS/(1000*high),equalized_tops=OPS*SM/(1000*occupied))
    return basic
def verify(doc,trace):
    arms=read(root/'warp_compile.json')
    need(doc['complete'] is True and doc['codes']==sha(encode(arms)) and doc['trace']==sha(trace),'binding')
    need(doc['inputs']==sha(encode(read(root/'fp4_inputs.json')['screen'])),'inputs')
    order=list(layout());rows=doc['rows']
    need(len(rows)==len(order)==80 and set(doc['capacity'])==set(arms),'record counts')
    cp=stream_meter.replay(doc,set(range(13))|{13+2*len(rows),14+2*len(rows)})
    need(len(cp)==15+len(rows)*2,'check count')
    cursor=0;last=cp[12][1];profile=defaultdict(list);values=defaultdict(list)
    for i,(r,(phase,index,tag)) in enumerate(zip(rows,order)):
        need((r['phase'],r['index'],r['tag'])==(phase,index,tag) and number(r['index']),'schedule')
        need(r['boundaries'] is True and number(r['errors']) and r['errors']==0 and r['words']==WORDS,'comparison')
        a,b,t,z,e=(r[k] for k in ['start','begin','end','checked','event'])
        need(all(number(v) for v in (a,b,t,z,e)) and 0<e<NS and
             last<=a<=cp[13+2*i][0]<=cp[13+2*i][1]<=b<t<=cp[14+2*i][0]<=cp[14+2*i][1]<=z,'timing')
        need(least_ps(e)<=(t-b+1_000_000)*1000,'event outside synchronization')
        last=z
        arm=arms[tag];cap=doc['capacity'][tag]*arm['nt']//32
        need(number(doc['capacity'][tag]) and number(cap) and 0<cap<=48 and
            0<arm['reg']<=255 and 32*cap*arm['reg']<=65536,'capacity')
        active=phase in ('forward','reverse')
        if active:values[tag].append(e)
        if tag.endswith('_m'):
            n=arm['warps'];w=n*REC.size;raw=trace[cursor:cursor+w]
            need(sha(raw)==r['digest'] and len(raw)==w,'warp bytes')
            cursor+=w
            if active:profile[tag].append(one(raw,n,cap,e))
        else:need(r['digest'] is None,'unexpected trace')
    need(cursor==len(trace) and last<=cp[-2][0],'lifetime')
    out={}
    for tag in TAGS:
        marked=tag+'_m';u=values[tag];v=values[marked];q=profile[marked]
        need(len(q)==len(u)==len(v)==8,'pair count')
        good=[z for z in q if z['valid']]
        nc=arms[tag]['nt']//32
        z=dict(control_capacity=doc['capacity'][tag]*nc,marked_capacity=doc['capacity'][marked]*nc,
             control_event_tops=tops(len(u),sum(u)),marked_event_tops=tops(len(v),sum(v)),
             timing_change_pct=100*(sum(v)/sum(u)-1),valid=len(good),per_launch=q)
        if len(good)==len(q):
            active=sum(r['union_sm_ns'] for r in q);total=sum(r['span_ns'] for r in q)
            z.update(fill=active/(SM*total),envelope_tops=tops(len(q),total),
                 equalized_tops=len(q)*OPS*SM/(1000*active),overlap=sum(r['warp_ns'] for r in q)/(SM*total),
                 finish_range_ns=stats([r['finish_range_ns'] for r in q]),median_clock=median(r['median_clock_mhz'] for r in q),
                 overlaps_above_capacity=sum(r['peak_overlapping']>r['nominal_capacity'] for r in q))
        out[tag]=z
    return dict(diagnostic=True,qualification=False,measured_pairs=32,unscored=16,words=WORDS*len(rows),cases=out)
def audit(folder):
    import client_watch,pdh_pair
    doc=read(folder/'markers.json.gz')
    client_watch.audit(doc)
    pdh_pair.audit(doc)
    r=verify(doc,cut(folder/'warps.bin.gz'))
    need(encode(r)==encode(read(folder/'marker-results.json')),'reported summary')
    return r
if __name__=='__main__':
    result=audit(Path(sys.argv[1]))
    for name,v in result['cases'].items():
        print(name,v['control_capacity'],v['marked_capacity'],v['timing_change_pct'],v['valid'],v.get('fill'),v.get('equalized_tops'))
