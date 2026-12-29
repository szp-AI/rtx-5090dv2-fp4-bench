"""Independent reduction of four fixed-work trials using Python integer arithmetic."""
from pathlib import Path
from statistics import median
import gzip,hashlib,json,math,sys
here=Path(__file__).resolve().parent
base=here.parent if (here.parent/'r61').is_dir() else here.parent/'release'
N=4_177_920
U=N*2*128*65536
def need(q,msg):
    if not q:raise ValueError(msg)
def near(x,y):
    if type(y) is dict:
        need(set(x)==set(y),'keys')
        for k in x:near(x[k],y[k])
    elif type(y) is list:
        for a,b in zip(x,y,strict=True):near(a,b)
    elif type(y) is float:need(type(x) in (int,float) and math.isclose(x,y,rel_tol=2e-14,abs_tol=1e-13),'ratio')
    else:need(type(x) is type(y) and x==y,'field')
def resource(arm,b):
    n=arm['nt'];r=arm['reg']
    need(all(type(i) is int and i>0 for i in [b,n,r]) and r<=255 and not n%32,'parameters')
    upper=min(1536//n,65536//(n*r))
    need(0<b<=upper,'capacity')
    return dict(threads=n,reported_blocks=b,registers=r,registers_per_sm=b*n*r,upper=upper,warps=n*b//32)
def metrics(rows):
    need(rows,'empty')
    n=sum(x['count'] for x in rows)
    w=sum(x['end_ns']-x['begin_ns'] for x in rows)
    t=sum(x['event_ns'] for x in rows)
    a=sum(x['checked_ns']-x['include_start'] for x in rows)
    need(a>=w>0 and t>0,'timers')
    return dict(launches=n,wall_ns=w,event_ns=t,checked_ns=a,wall_TOPS=U*n/(1000*w),
                event_TOPS=U*n/(1000*t),checked_TOPS=U*n/(1000*a),
                target_ns=U*n//3352000,within_wall=U*n>=w*3352000)
def ratio(rows,pick):
    m=metrics([v for v in rows if v['tag']=='q0'])
    t=metrics([v for v in rows if v['tag']==pick])
    need(m['launches']==t['launches'],'exposure')
    return dict(base=m,candidate=t,wall_ratio=m['wall_ns']/t['wall_ns'],event_ratio=m['event_ns']/t['event_ns'])
def trial(name,ref):
    raw=(here/(name+'.json.gz')).read_bytes()
    v=json.loads(gzip.decompress(raw))
    need(v['complete'] is True,'end')
    p=v.get('winner',v.get('pick'))
    arms=json.loads((base/ref).read_bytes())['arms']
    keys=set(arms) if name!='paired' else {'q0',p}
    need(set(v['device_capacity'])==keys,'keys')
    caps={k:resource(arms[k],v['device_capacity'][k]) for k in keys}
    mistakes=sum(1536//arms[k]['nt']-c['upper'] for k,c in caps.items())
    rows=v['rows']
    full=[r for r in rows if r['phase']!='layout']
    temp=[r['C'] for r in v['samples']]+[z['C'] for r in v['rechecks'] for z in r[3:]]
    need(all(r['errors']==0 and r['boundaries'] is True and r['words']==r['count']*N for r in rows),'words')
    chosen=[r for r in full if r['phase'] in ('paired','holdout') and r['tag'] in (p,'q0')]
    ids={r['index'] for r in chosen}
    ratios=[ratio([r for r in chosen if r['index']==i],p)['wall_ratio'] for i in ids]
    sides=[ratio([r for r in chosen if r['side']==i],p)['wall_ratio'] for i in (0,1)]
    indiv=[metrics([r]) for r in full]
    return dict(name=name,pick=p,sha256=hashlib.sha256(raw).hexdigest(),caps=caps,
            impossible_in_thread_only_check=mistakes,combined=ratio(chosen,p),
            input_count=len(ids),better_inputs=sum(v>1 for v in ratios),median_ratio=median(ratios),by_side=sides,
            max_C=max(temp),rows=len(rows),non_layout_batches=len(full),launches=sum(r['count'] for r in rows),
            full_launches=sum(r['count'] for r in full),words=sum(r['words'] for r in rows),
            peak_wall=max(x['wall_TOPS'] for x in indiv),peak_event=max(x['event_TOPS'] for x in indiv),
            target_batches=sum(x['within_wall'] for x in indiv))
def calculate():
    t=[trial(k,f) for k,f in [('measured','r61/host.json'),('paired','r61/host.json'),
        ('panel12','r62/targets.json'),('panel24','r63/targets24.json')]]
    def tally(k):return sum(a[k] for a in t)
    peak=max(a['peak_wall'] for a in t)
    return dict(trials=t,batches=tally('rows'),launches=tally('launches'),full_launches=tally('full_launches'),
        words=tally('words'),target_batches=tally('target_batches'),full_batches=tally('non_layout_batches'),
        peak_wall=peak,peak_event=max(a['peak_event'] for a in t),max_C=max(a['max_C'] for a in t),
        launch_budget_ns=U//3352000,gap_even_fastest=3352/peak-1,continuous_verdict=None)
if __name__=='__main__':
    r=calculate()
    near(json.loads((here/'overview.json').read_bytes()),r)
    print(json.dumps({k:v for k,v in r.items() if k!='trials'},sort_keys=True))
