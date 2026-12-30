"""Fixed input, instruction mix and chronology for the six-fragment H pilot."""
from pathlib import Path
from collections import Counter
from itertools import product
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from stream_protocol import sha,encode,read,save,need,WORDS,OPS
from six_deck import definitions,TAGS,actual,verify,INFILE
PLAN=HERE/'six_match.json'
SOURCES=('six_deck.py six_deck.json six_match.py six_pilot.py six_dual.cjs six_rehearse.py '
         'stream_protocol.py fp4_choices.py six_build.py six_scale_build.py stream_device.py '
         'stream_meter.py precheck.py client_watch.py pdh_pair.py pdh_spacing.py section_limits.py '
         'stream_exact.cjs pdh_spacing.cjs six_study.json.gz six_scale.json.gz six_h.cu '
         'six_scale_h.cu stream_plan.json fp4_inputs.json twelve_inputs.json').split()
VERSION='h-12-prior-mirror-1'
AXES=('wall_ns','event_ns','checked_ns')
GOAL_MILLI=3352000
def keys(digest):
    # Each sequence uses the same freshly fixed label permutation.
    return sorted(TAGS,key=lambda k:sha((VERSION+'/'+digest+'/'+k).encode('ascii')))
def records(deck):
    order=keys(deck)
    for key in order:yield ('layout',0,-1,key,1)
    for key in reversed(order):yield ('warmup',1,-1,key,1)
    for j in range(10):
        prefix=[order[(j+v)%10] for v in (2,6,9)]
        seq=[order[(j+k)%10] for k in (0,1,9,2,8,3,7,4,6,5)]
        for pos,tag in enumerate([seq[0],*seq,*reversed(seq)]):
            side=(pos-1)//10
            for phase,p in zip(('lead1','lead2','lead3'),prefix):yield (phase,j+2,side,p,4)
            yield ('probe' if pos else 'bridge',j+2,side,tag,4)

def geometry(seq):
    need(len(seq)==860 and sum(x[-1] for x in seq)==3380,'work')
    require=set(TAGS)
    scored=[(i,row) for i,row in enumerate(seq) if row[0]=='probe']
    need(len(scored)==200 and Counter(x[3] for x in seq)=={t:86 for t in TAGS},'equal exposure')
    need(all(row[4]==(1 if j<20 else 4) for j,row in enumerate(seq)),'batch length')
    prior=Counter();ranks=Counter();lead_counts=Counter()
    for i,(_,key,side,tag,n) in scored:
        p0,extra,p1=seq[i-7:i-4],seq[i-4],seq[i-3:i]
        need(extra[0] in ('probe','bridge') and all(s[1]==key and s[4]==4 for s in seq[i-7:i+1]),'context')
        need([r[3] for r in p0]==[r[3] for r in p1] and [x[0] for x in p1]==['lead1','lead2','lead3'],'prefix repeat')
        prior[tag,extra[3]]+=1
        ranks[tag,side,((i-20)%84-7)//4-side*10]+=1
        for j,s in enumerate(p1):lead_counts[tag,j,s[3]]+=1
    need(prior==Counter({k:2 for k in product(TAGS,repeat=2)}) and
         ranks==Counter(product(TAGS,range(2),range(10))) and
         lead_counts==Counter({k:2 for k in product(TAGS,range(3),TAGS)}),'history or positions')
    for key in range(2,12):
        selected=[(i,row) for i,row in scored if row[1]==key]
        need(len(selected)==20 and len({tuple(t[3] for t in seq[i-3:i]) for i,r in selected})==1,'same prior')
        for orientation in range(2):
            need({s[3] for i,s in selected if s[2]==orientation}==require,'forward and backward')
        need(len({sum(i for i,r in selected if r[3]==tag) for tag in TAGS})==1,'ordinal balance')
    return dict(epochs=10,rows=len(seq),launches=3380,full_launches=3370,verified_words=3380*WORDS,
        scored_batches=len(scored),scored_launches=800,probe_per_label=20,
        common_preceding_launches=12,previous_probe_or_bridge_per_pair=2,
        assignment=sha(encode(seq)),direct_threshold_ns=4*OPS//GOAL_MILLI)

def make_plan():
    deck=verify(read(INFILE))
    return dict(schema=VERSION,device_run=False,arms=definitions(),order=keys(deck),deck=deck,
        exposure=geometry(list(records(deck))),goal_milli=GOAL_MILLI,ops=OPS,words=WORDS,
        max_seconds=175,source={k:sha((HERE/k).read_bytes()) for k in SOURCES})
def locked():
    p=make_plan()
    need(encode(p)==PLAN.read_bytes(),'schedule / source changed')
    return p
def axis(row,name):
    return row['checked_ns']-row['include_start'] if name=='checked_ns' else row[name]
def summarize(rows,capacities):
    scored=[q for q in rows if q['phase']=='probe']
    results={};envelope={};treatment={}
    for tag in TAGS:
        group=[q for q in scored if q['tag']==tag]
        need(len(group)==20,'observations')
        totals={};by_side={}
        for key in AXES:
            values=[axis(q,key) for q in group]
            totals[key]=dict(total_ns=sum(values),min_ns=min(values),milli=80*OPS//sum(values),
                at_goal=sum(GOAL_MILLI*t<=4*OPS for t in values))
            by_side[key]=[sum(axis(q,key) for q in group if q['side']==side) for side in (0,1)]
        results[tag]=dict(total=totals,sides=by_side,capacity=capacities[actual(tag)])
    for key in AXES:
        units={}
        for q in scored:units.setdefault((q['index'],q['side']),{})[q['tag']]=axis(q,key)
        need(len(units)==20 and all(set(s)==set(TAGS) for s in units.values()),'comparison cells')
        best=sum(min(v.values()) for v in units.values())
        envelope[key]=dict(select_after_ns=best,select_after_milli=80*OPS//best,
            fastest_single_ns=min(min(v.values()) for v in units.values()),
            count_at_goal=sum(m[key]['at_goal'] for m in (v['total'] for v in results.values())))
    for a,b in [('q0','q0_repeat')]+[('h'+str(w),'p'+str(w)) for w in (64,128,256,512)]:
        pair={}
        for key in AXES:
            def blocks(k):
                return [sum(axis(q,key) for q in scored if q['index']==j and q['tag']==k) for j in range(2,12)]
            x,y=blocks(a),blocks(b)
            pair[key]=dict(paired_ns=[v-u for v,u in zip(x,y)],faster=sum(u<v for v,u in zip(x,y)),
                slower=sum(u>v for v,u in zip(x,y)))
        treatment[b]=pair
    return dict(arms=results,per_input_best=envelope,paired=treatment,
        all_batch_time_ns=rows[-1]['checked_ns']-rows[0]['include_start'],
        observed_words=sum(r['words'] for r in rows),qualification=None,continuous_seconds=None)
if __name__=='__main__':
    need(sys.argv[1:] in (['--freeze'],['--verify']),'mode')
    if sys.argv[1]=='--freeze':save(PLAN,make_plan(),False)
    a=locked()
    print(VERSION,sha(encode(a)),a['exposure'])
