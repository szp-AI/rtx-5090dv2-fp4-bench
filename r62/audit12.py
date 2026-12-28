"""Exact offline review of the three-panel, two-history comparison."""
from pathlib import Path
from fractions import Fraction as F
import sys,json,gzip,math
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import trial12 as t
from trial12 import need,canonical,protocol as p
import review
P=F(25561,25000)
def compare(block,pick,clock):
    base=[q for q in block if q['tag']=='q0']
    arm=[q for q in block if q['tag']==pick]
    need(len(base)==len(arm)>0 and len(base)+len(arm)==len(block),'equal comparison')
    a=p.speed(arm,clock);b=p.speed(base,clock)
    return dict(n=len(arm),candidate=float(a),baseline=float(b),ratio=float(a/b),
        gain=a>P*b,absolute=a>F('2311.78'),fine=a>F('2311.7824'),target=a>=3352)
def measures(d):
    samples=d['samples'];rows=d['rows']
    base=review.meter(d,rows,first=26,required=('screen','holdout'))
    start=rows[0]['include_start'];end=rows[-1]['checked_ns']
    i=max(j for j,z in enumerate(samples) if z['e1_ns']<=start and j<=12)
    k=min(j for j,z in enumerate(samples) if z['e0_ns']>=end)
    need(i==12 and i<k,'sensor boundaries')
    pairs=list(zip(samples[i:k],samples[i+1:k+1]))
    upper=max(b['e1_ns']-a['e0_ns'] for a,b in pairs)
    lower=max(b['e0_ns']-a['e1_ns'] for a,b in pairs)
    event_sum=sum(z['event_ns'] for z in rows);wall_sum=sum(z['wall_ns'] for z in rows)
    excess=[z['event_ns']-z['wall_ns'] for z in rows]
    admissible=all(999*z['event_ns']-2_000_000<=1000*z['wall_ns'] for z in rows)
    base.update(energy_bracket=[i,k],max_energy_gap_lo_ns=lower,max_energy_gap_hi_ns=upper,
            actual_spacing_ok=upper<=10**9,event_sum_ns=event_sum,wall_sum_ns=wall_sum,
            excess_count=sum(x>0 for x in excess),max_event_excess_ns=max(excess),timers_ok=admissible)
    return base
def replay(plan,d):
    need(set(d)==set('input_contract code complete rows samples checkpoints rechecks seen final_check after_release device_capacity pick end_ns'.split()),'scope')
    need(d['code']==t.sources() and d['input_contract']==t.CONTRACT and d['complete'] is True,'documents')
    rows=d['rows'];arms=plan['arms']
    need(len(rows)==238 and set(d['device_capacity'])==set(arms),'count')
    occupancy={}
    for k,m in arms.items():
        a=d['device_capacity'][k]
        need(type(a) is int and 0<a*m['nt']<=1536,'device census')
        occupancy[k]=a*m['nt']//32
    pick=None;last=0
    for i,(q,slot) in enumerate(zip(rows,plan['schedule'],strict=True)):
        need(set(q)==set('phase index side tag count words errors boundaries include_start begin_ns end_ns checked_ns event_ns wall_ns'.split()),'columns')
        need(all(type(x) is int and 0<=x<2**53 for k,x in q.items() if k not in ('phase','tag','boundaries')),'field')
        if i==78:
            pick=p.choose(rows[:i],arms)
            need(pick==d['pick'],'selected image')
        phase,n,direction,tag,count=slot
        need([q[f] for f in ('phase','index','side','tag','count')]==[phase,n,direction,pick if tag=='pick' else tag,count],'schedule')
        need(q['boundaries'] is True and not q['errors'] and q['words']==p.WORDS*count,'full comparison')
        a,b,s,e=q['include_start'],q['begin_ns'],q['end_ns'],q['checked_ns']
        need(last<=a<=b<s<e and a<100*10**9 and 0<s-b==q['wall_ns']<1_400_000_000 and
             0<q['event_ns']<1_200_000_000,'time order')
        last=e
    ready=measures(d)
    eligible=ready['actual_spacing_ok'] and ready['timers_ok']
    score={};aggregate={};trips={}
    for timer in ('wall_ns','event_ns'):
        sub=[r for r in rows if r['phase']=='holdout']
        totals=compare(sub,pick,timer)
        aggregate[timer]=totals
        split=[];matched=[]
        for side in [0,1]:
            cohort=[r for r in sub if r['side']==side]
            z=compare(cohort,pick,timer)
            history={k:[] for k in ('00','01','10','11')}
            pos=[[] for _ in range(8)]
            for k in range(78,238,10):
                if rows[k]['side']!=side:continue
                for j in range(8):
                    suffix=rows[k+j:k+j+3]
                    prior=''.join('1' if a['tag']==pick else '0' for a in suffix[:2])
                    history[prior].append(suffix[-1]);pos[j].append(suffix[-1])
            split.append(z)
            pairs={k:compare(seq,pick,timer) for k,seq in history.items()}
            cells=[compare(seq,pick,timer) for seq in pos]
            need(all(r['n']==8 for r in pairs.values()) and all(r['n']==4 for r in cells),'history coverage')
            matched.append(dict(history=pairs,position=cells))
        score[timer]=split;trips[timer]=matched
    tests=[x for key in score for x in score[key]]
    raw=any(q['gain'] or q['absolute'] for q in tests)
    need(sum(r['words'] for r in rows)==3651502080,'coverage volume')
    return dict(eligible=eligible,signal=raw if eligible else None,all_four=all(q['target'] for q in tests) if eligible else None,
        qualification=None,pick=pick,coverage=ready,score=score,aggregate=aggregate,subsets=trips,
        words=3651502080,launches=874,scored_launches=512,capacity=occupancy)
if __name__=='__main__':
    d=t.frozen()
    if len(sys.argv)==1:print('Offline plan only.',len(d['arms']),'images.',len(d['schedule']),'batches.')
    else:
        v=json.loads(gzip.decompress(Path(sys.argv[1]).read_bytes()))
        print(canonical(replay(d,v)).decode('ascii'))
