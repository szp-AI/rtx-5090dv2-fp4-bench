"""Diagnose the host service times, cadence misses and four-slot occupancy."""
from pathlib import Path
import collections,itertools,struct,sys,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from audit_host import verify,content,PERIOD,L,distribution,check

def analyze(path):
    m,parts=content(path/'complete.npz')
    d=verify(m,parts,(path/'expected.bin').read_bytes())
    check(d['shots']==L and m['pace_ns']==PERIOD and m['ring']==4,'full only')
    rows=list(struct.iter_unpack('<18q',parts['samples']))
    delay=m['model_delay_ns']
    fields=collections.defaultdict(list)
    misses=[];tails=collections.Counter();total=collections.Counter()
    priorities=('comparison','input','reference','reference_batch','emulated','emulated_batch')
    slots=collections.Counter()
    for i,row in enumerate(rows):
        start=row[0];finish=row[-1];release=row[4]
        due=(i+1)*PERIOD
        t0=start-i*PERIOD
        lag=finish-due
        waited=release-(start+delay)
        tail=finish-release
        check(waited>=0 and t0>=0 and lag==t0+waited+delay+tail-PERIOD,'accounting')
        service=finish-start
        kind='on_time' if lag<=0 else ('service' if service>PERIOD else 'dispatch')
        total[kind]+=1
        if i>=4:
            gap=start-rows[i-4][-1]
            check(gap>=0,'reuse gap')
            fields['reuse_margin'].append(gap)
        active=1+sum(q[-1]>start for q in rows[max(0,i-3):i])
        slots[active]+=1
        done=row[6:17:2]
        last=max(done)
        name=priorities[done.index(last)]
        fields['release_overshoot'].append(waited)
        fields['postrelease_budget'].append(due-release)
        fields['postrelease_work'].append(tail)
        fields['commit_tail'].append(finish-last)
        fields['earliest_next_slot'].append((i+4)*PERIOD-finish)
        if lag>0:
            tails[name]+=1
            misses.append(dict(index=i,lag=lag,dispatch=t0,release_overshoot=waited,
                       postrelease=tail,last_completed=name,commit_tail=finish-last))
    check(total['service']==d['service_over_period'] and len(misses)==d['after_due'],'miss counts')
    streaks=[len(list(g)) for _,g in itertools.groupby(enumerate(misses),lambda x:x[1]['index']-x[0])]
    return dict(period_ns=PERIOD,modeled_release_ns=delay,shots=L,counts=dict(total),
        max_outstanding=max(slots),outstanding_at_start=dict(sorted(slots.items())),
        miss_streaks=len(streaks),longest_miss_streak=max(streaks,default=0),
        last_reader_on_misses=dict(tails),stats_ns={k:distribution(a) for k,a in fields.items()},
        last_due_margin_ns=L*PERIOD-rows[-1][-1],final_close_ns=m['elapsed_ns']-rows[-1][-1],
        worst_12=sorted(misses,key=lambda v:-v['lag'])[:12])
if __name__=='__main__':
    print(json.dumps(analyze(Path(sys.argv[1])),indent=2))
