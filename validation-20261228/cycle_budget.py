"""Conditional activity accounting on the already published R65 capture.
Recompute every entry from measured sums. The products of marginal maxima
need not be jointly achievable. They are neither hardware bounds nor scores.
"""
from fractions import Fraction as F
from pathlib import Path
from collections import Counter,defaultdict
import json,hashlib,gzip,sys,argparse,math
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import save,read,sha,need,encode,OPS,GOAL
T=2139095040
K=F(32768,1000)     # logical operations per Tensor execution / 1000 for ns to TOPS
HASH='5097b6a87f9207c34cb76446c5610d157c88c1980c410434d5cdefd69fe5163c'
PLAN='7d5a08146a8692bf5a873068425215256bd2035235451a3fdcbaa67a0ba9a023'
ARMS=('q0','c8x64','p16t0321u32','xv32O3')
METRICS=dict(M='smsp__warps_issue_stalled_math_pipe_throttle.sum',
             S='smsp__warps_issue_stalled_short_scoreboard.sum',
             W='smsp__warps_active.sum',I='sm__issue_active.sum',P='sm__pipe_tensor_cycles_active.sum')
BASE=['sm__cycles_elapsed.sum','sm__cycles_active.sum','sm__inst_executed_pipe_tensor.sum','smsp__warps_eligible.sum']
def ratios(rows):
    # rows contain elapsed cycles, active cycles, Tensor executions, time in ns and position.
    need(rows and all(all(type(v) is int for v in r) and len(r)==5 and
             0<r[1]<=r[0] and r[2]==T and 0<r[3]<10**9 and r[4]>=0 for r in rows),'record')
    e,a,t,d=[sum(col) for col in list(zip(*rows))[:4]]
    rate=max(rows,key=lambda r:F(r[2],r[1]))
    cycles=max(rows,key=lambda r:F(r[0],r[3]))
    def same(r):return K*r[2]*r[0]/(r[1]*r[3])
    best=max(rows,key=same)
    mix=K*rate[2]*cycles[0]/(rate[1]*cycles[3])
    actual=K*t/d
    def row(z):
        return dict(elapsed=z[0],active=z[1],duration=z[3],tops=float(K*z[2]/z[3]))
    need(actual<=actual*e/a and actual<=same(best)<=mix,'upper calculations')
    return dict(n=len(rows),sum_elapsed=e,sum_active=a,sum_duration=d,
                measured=float(actual),active_share=a/e,pooled_full=float(actual*e/a),
                fastest=float(K*T/min(r[3] for r in rows)),same_full=float(same(best)),
                marginal_full=float(mix),selected=[row(z) for z in (rate,cycles,best)],witnesses=[rate[4],cycles[4],best[4]],
                max_ops_per_active=32768*rate[2]/rate[1],max_aggregate_cycles_ns=cycles[0]/cycles[3],
                needed_ops_per_active=GOAL*1000*cycles[3]/cycles[0],
                needed_factor=float(GOAL/mix),reaches=bool(mix>=GOAL))
def unfold(p):
    need(p['plan']==PLAN and p['complete'] and p['after_release'] and len(p['groups'])==36 and
         len(p['rows'])==588 and all(r['errors']==0 and r['boundaries'] and r['words']==4177920
                                    for r in p['rows']),'R65 evidence')
    seen={};parts=[];controls=[]
    for group,g in enumerate(p['groups']):
        seq=p['rows'][12+group*16:28+group*16]
        need(len(seq)==16,'group size')
        if g is None:
            need(all(r['phase']=='plain' for r in seq),'plain timing')
            controls.extend(seq)
            continue
        need(g['manual'] is True and g['passes']==1 and g['dropped']==0 and g['metrics'][:4]==BASE and
            len(g['metrics'])==5 and len(g['raw'])==len(g['planned'])==len(g['event_ns'])==16,'single pass')
        k=next(m for m in METRICS if METRICS[m]==g['metrics'][-1])
        for i,(x,r,planned,ns) in enumerate(zip(g['raw'],seq,g['planned'],g['event_ns'])):
            tag=r['tag'];j=r['index'];slot=r['slot']
            need(x['name']==planned==f'x{i:02}_{tag}_{j}_{slot}' and slot==i and r['phase']=='profiled'
                 and tag in ARMS and ns==r['event_ns'] and j in range(3,9)
                 and r['wall_ns']==r['end_ns']-r['begin_ns'] and len(x['counters'])==5,'row identity')
            counts=x['counters'][:3]
            need(all(type(v) in (int,float) and 0<v<2**53 and int(v)==v for v in counts),'counter resolution')
            e,a,t=map(int,counts)
            need((k,j,slot) not in seen,'duplicated sample')
            seen[k,j,slot]=tag
            parts.append((tag,k,j,e,a,t,ns,r['wall_ns'],group*16+i))
    need(len(controls)==96 and len(parts)==480 and
         Counter(r[:3] for r in parts)==Counter({(a,m,i):4 for a in ARMS for m in METRICS for i in range(3,9)}),
         'balanced labels')
    return parts,controls

def summarize(p):
    data,plain=unfold(p)
    panel={}
    for label,pos in [('event',6),('wall',7)]:
        def collect(z):return [(x[3],x[4],x[5],x[pos],x[-1]) for x in z]
        groups={a+'/'+m:ratios(collect([x for x in data if x[0]==a and x[1]==m])) for a in ARMS for m in METRICS}
        omit={}
        for c,key in enumerate(['implementation','mode','input']):
            omit[key]={str(t):ratios(collect([x for x in data if x[c]!=t]))['marginal_full']
                       for t in sorted(set(r[c] for r in data))}
        omit['slot']={str(slot):ratios(collect([x for x in data if x[-1]%16!=slot]))['marginal_full']
                       for slot in range(16)}
        panel[label]=dict(all=ratios(collect(data)),groups=groups,exclude_one=omit,
            plain_tops=OPS*len(plain)/(1000*sum(r[label+'_ns'] for r in plain)))
    return dict(version=1,source=HASH,plan=PLAN,scope='R65/observed-factors-only',panels=panel,
                device_pass=None,hardware_bound=None)
def verify(d):
    need(d['source']==HASH and d['plan']==PLAN and d['version']==1 and d['scope']=='R65/observed-factors-only'
         and d['device_pass'] is None and d['hardware_bound'] is None and set(d['panels'])=={'event','wall'}
         and OPS==T*32768,'scope')
    for k,g in d['panels'].items():
        a=g['all'];groups=g['groups']
        need(a['n']==480 and set(groups)=={i+'/'+m for i in ARMS for m in METRICS} and
             all(r['n']==24 for r in groups.values()) and 0<g['plain_tops']<4000,'groups')
        for key in ('sum_active','sum_elapsed','sum_duration'):
            need(sum(r[key] for r in groups.values())==a[key],'totals')
        for r in [*groups.values(),a]:
            n=r['n'];e=r['sum_elapsed'];b=r['sum_active'];ns=r['sum_duration']
            def near(x,y):return math.isfinite(x) and math.isclose(x,y,rel_tol=1e-12)
            need(0<b<=e and ns>0 and near(r['active_share'],b/e)
                and near(r['measured'],OPS*n/(1000*ns)) and near(r['pooled_full'],r['measured']*e/b)
                and near(r['marginal_full'],r['max_ops_per_active']*r['max_aggregate_cycles_ns']/1000)
                and near(r['needed_ops_per_active'],GOAL*1000/r['max_aggregate_cycles_ns'])
                and near(r['needed_factor'],GOAL/r['marginal_full']) and r['reaches']==(r['marginal_full']>=GOAL)
                and r['measured']<=r['fastest']<=r['same_full']<=r['marginal_full']<=a['marginal_full']
                and 0<r['pooled_full']<=r['marginal_full'] and len(r['witnesses'])==3 and
                all(type(i) is int and 0<=i<576 for i in r['witnesses']),'rate identities')
            u,v,w=r['selected']
            need(all(0<e0['active']<=e0['elapsed'] and 0<e0['duration']<10**9 and
                     near(e0['tops'],OPS/(e0['duration']*1000)) for e0 in (u,v,w))
                 and near(OPS/u['active'],r['max_ops_per_active'])
                 and near(v['elapsed']/v['duration'],r['max_aggregate_cycles_ns'])
                 and near(w['tops']*w['elapsed']/w['active'],r['same_full']),'selected factors')
        need(all(near(a[s],max(r[s] for r in groups.values()))
                    for s in ['max_ops_per_active','max_aggregate_cycles_ns','same_full','fastest']),'extrema')
        for axis,keys in [('implementation',ARMS),('mode',METRICS),('input',range(3,9)),('slot',range(16))]:
            q=g['exclude_one'][axis]
            need(set(q)==set(map(str,keys)) and max(q.values())==a['marginal_full'] and min(q.values())>0,'sensitivity')
    return {k:v['all'] for k,v in d['panels'].items()}
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path)
    args=parser.parse_args()
    target=root/'cycle_budget.json'
    if args.source:
        raw=args.source.read_bytes()
        need(sha(raw)==HASH,'R65 file')
        d=summarize(json.loads(gzip.decompress(raw)))
        verify(d)
        if not target.exists():save(target,d,False)
        need(encode(read(target))==encode(d),'mismatch')
    print(json.dumps(verify(read(target)),indent=1))

