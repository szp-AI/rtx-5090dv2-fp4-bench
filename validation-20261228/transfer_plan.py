"""Same sparse kernel, same bytes, different ways of poisoning device buffers.
Rows contain integer sums only. Repeated inputs across arms are intentional.
No portion of these crossover trials qualifies as a continuous performance run.
"""
from pathlib import Path
from collections import Counter
from fractions import Fraction
import sys,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import OPS,WORDS,NS,need,number,read,encode,sha,tops
TAG='q0'
ARMS=('memset','replica','host','device')
BLOCK=64
WARM=16
SIZE=2048
RUNS=8
SOURCES='transfer_plan.py transfer_device.py transfer_review.py stream_protocol.py stream_run.py stream_device.py stream_review.py pdh_spacing.py policy_meter.py policy_probe.py nvml_observe.py stream_meter.py stream_plan.json client_watch.py pdh_pair.py precheck.py fp4_registry.py fp4_choices.py'.split()
ORDER=((0,0),(1,3),(1,2),(0,1),(1,1),(0,2),(0,3),(1,0))
def route(rotation):
    cycle=[(x+j)%4 for j in range(4) for x in (0,1,3,2)]
    return [ARMS[(q+rotation)%4] for q in cycle+cycle[::-1]]
def check_order(order):
    need(tuple(order)==ORDER and len(order)==RUNS,'round identities')
    paths=[]
    for seed,r in order:
        a=route(r)
        need(len(a)*BLOCK==SIZE and a==a[::-1] and set(Counter(a).values())=={8},'block counts')
        for j in range(4):need(set(a[j:16:4])==set(ARMS),'position')
        pairs=Counter((a[i-1],a[i]) for i in range(16) if i%4)
        need(len(pairs)==12 and all(k!=v and n==1 for (k,v),n in pairs.items()),'predecessor')
        paths.append(a)
    for seed in (0,1):
        need(sum(i for i,z in enumerate(order) if z[0]==seed)==14,'epoch drift')
        selected=[paths[j] for j,z in enumerate(order) if z[0]==seed]
        for idx in range(SIZE//BLOCK):
            need(set(q[idx] for q in selected)==set(ARMS),'matching inputs')
    for idx in range(SIZE//BLOCK):
        for arm in ARMS:
            need(sum(j for j in range(RUNS) if paths[j][idx]==arm)==7,'common linear drift')
    return paths
def contract():
    spec=read(root/'stream_plan.json')
    paths=check_order(ORDER)
    return dict(version=1,op='same-kernel-transport',tag=TAG,image=spec['arms'][TAG]['image'],
        manifests=spec['main_manifests'],inputs=SIZE*2,repetitions=4,total=RUNS*SIZE,
        block=BLOCK,unscored_per_block=WARM,orders=paths,session_epochs=[x[0] for x in ORDER],
        bindings={k:sha((root/k).read_bytes()) for k in SOURCES},minimum_pct=0.5,
        metric='signed_elapsed_ns',claim=None)
def sealed():
    q=contract()
    need(encode(q)==encode(read(root/'transfer_plan.json')),'changed transfer plan')
    return sha(encode(q))
def segment(rows,gaps,lo,hi):
    x=rows[lo:hi]
    host_start=rows[lo-1][6] if lo else 0
    return [x[-1][6]-host_start,sum(y[8] for y in x),sum(gaps[lo:hi]),
            sum(y[7] for y in x),sum(y[9] for y in x)]
def compress(rows,gaps):
    need(len(rows)==len(gaps)==SIZE and gaps[0]==0,'observation length')
    return [[*segment(rows,gaps,j,j+BLOCK),*segment(rows,gaps,j+WARM,j+BLOCK)] for j in range(0,SIZE,BLOCK)]
def summarize(q):
    paths=check_order(ORDER);records=q['records']
    need(q['contract']==sealed() and q['duration_claim'] is None and len(records)==RUNS,'measurement identity')
    need(number(q['max_gap_ns']) and 0<q['max_gap_ns'] and number(q['sensor_queries']) and
         q['sensor_queries']>=RUNS*2 and q['uninterrupted_telemetry'] is (q['max_gap_ns']<=NS),'telemetry')
    parts=[]
    for i,(record,sequence) in enumerate(zip(records,paths)):
        data=record['segments'];wall=record['elapsed_ns'];span=record['compute_span_ns']
        need(len(data)==len(sequence) and number(wall) and 0<wall<160*NS and
            number(span) and 0<span<=wall+1_000_000,'episode')
        for j,(z,arm) in enumerate(zip(data,sequence)):
            need(len(z)==10 and all(number(x) for x in z) and all(z[k]>0 for k in (0,1,3,4,5,6,8,9))
                 and all(z[k]>z[k+5] for k in (0,1,3,4)) and z[2]>=z[7] and z[1]+z[2]<=z[0]+10**9 and z[6]+z[7]<=z[5]+10**9,'segment fields')
            parts.append((i,j,arm,z))
        need(abs(span-sum(v[1]+v[2] for v in data))<SIZE*3000+1_000_000 and
             sum(x[0] for x in data)+record['last_join_ns']==wall and number(record['last_join_ns']),'GPU span and end')
    need(len(parts)==RUNS*SIZE//BLOCK,'volume')
    def rates(items,a,full=False):
        k=0 if full else 5
        times=[z[k:k+5] for _,_,name,z in items if name==a]
        n=len(times)*(BLOCK if full else BLOCK-WARM)
        need(n>0,'unmatched scope')
        wall,event,gaps,pre,post=map(sum,zip(*times))
        return dict(launches=n,tops=tops(n,wall),compute_tops=tops(n,event),
            gap_us=gaps/(n*1000),recorded_prep_us=pre/(n*1000),recorded_return_us=post/(n*1000),
            ms_per_receipt=wall/(n*1e6),elapsed_ns=wall)
    def gain(items,a,full=False):
        y=rates(items,a,full);x=rates(items,ARMS[0],full)
        need(x['launches']==y['launches'],'matched counts')
        return float(100*(Fraction(x['elapsed_ns'],y['elapsed_ns'])-1))
    def contrast(a):
        by_input=[gain([p for p in parts if ORDER[p[0]][0]==i],a) for i in [0,1]]
        by_order=[gain([p for p in parts if p[0]==i],a) for i in range(RUNS)]
        by_half=[gain([p for p in parts if (p[1]>=16)==i],a) for i in [False,True]]
        return dict(combined=rates(parts,a),untrimmed=rates(parts,a,True),gain=gain(parts,a),
             untrimmed_gain=gain(parts,a,True),input=by_input,rounds=by_order,halves=by_half)
    stats={a:contrast(a) for a in ARMS}
    placebo=stats['replica']
    floor=max(.5,*map(abs,placebo['input']+placebo['halves']+[placebo['gain'],placebo['untrimmed_gain']]))
    picks=[]
    for tag in ARMS[2:]:
        s=stats[tag]
        s['signal']=bool(min([s['untrimmed_gain'],s['gain'],*s['input'],*s['halves']])>floor
             and sum(v>0 for v in s['rounds'])>=7 and q['uninterrupted_telemetry'] is True)
        if s['signal']:picks.append((-s['gain'],tag))
    return dict(shots=SIZE*RUNS,distinct=SIZE*2,checked_words=SIZE*RUNS*WORDS,
        stats=stats,threshold=floor,retest=min(picks)[1] if picks else None,device_pass=None)
if __name__=='__main__':
    print(json.dumps(summarize(read(root/'transfer_summary.json')),indent=2))
