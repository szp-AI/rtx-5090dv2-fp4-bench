"""Additional comparisons on the frozen R38 data, using only the standard library."""
from pathlib import Path
import sys,hashlib,json,gzip,statistics,random,math,itertools
from fractions import Fraction
root=Path(__file__).resolve().parent
OPS=70093866270720
M=170
TARGET=3352
def require(q,msg):
    if not q:raise ValueError(msg)
def load(p):return json.loads(gzip.decompress(p.read_bytes()))
def rate(n,d):return OPS*n/(1000*d)
def ratio(a,b):return float((Fraction(a,b)-1)*100)
def short(q):
    result={}
    arms=q['plan']['steady'][0]
    rows={(x['j'],x['side'],x['tag']):x for x in q['rows']}
    require(len(rows)==len(q['rows'])==12*2*len(arms),'coverage')
    require(len({x['binding_sha256'] for x in q['rows']})==12,'distinct')
    for j in range(12):
        items=[rows[j,i,k] for i in range(2) for k in arms]
        require(len({x['binding_sha256'] for x in items})==1 and all(x['ok'] and x['launches']==1
           and x['work']['ops']==OPS and x['n']==32768 for x in items),'equal work')
        z=[[x['tag'] for x in q['rows'] if x['j']==j and x['side']==i] for i in (0,1)]
        require(z[0]==z[1][::-1],'arm order')
    for t in arms:
        out=[]
        for field in ['wall_ns','event_ns']:
            pairs=[]
            for j in range(12):
                if t=='q0':
                    a,b=[rows[j,i,t][field] for i in range(2)]
                else:
                    a,b=[sum(rows[j,i,k][field] for i in range(2)) for k in ['q0',t]]
                pairs.append((a,b))
            pair_pct=[ratio(*pair) for pair in pairs]
            total=ratio(sum(x for x,y in pairs),sum(y for x,y in pairs))
            # Resample entire inputs, never rows within one input. This is a
            # descriptive sensitivity check, not a statement about 30 minutes.
            rng=random.Random(156620)
            bs=[]
            for _ in range(20000):
                p=rng.choices(pairs,k=len(pairs))
                bs.append((sum(x for x,y in p)/sum(y for x,y in p)-1)*100)
            bs.sort()
            changes=[a-b for a,b in pairs]
            absolute=abs(sum(changes))
            p_exact=sum(abs(sum(d*s for d,s in zip(changes,signs)))>=absolute
                     for signs in itertools.product([-1,1],repeat=12))/4096
            out.append(dict(timer=field,total_pct=total,win=sum(v>0 for v in pair_pct),
                min_pct=min(pair_pct),max_pct=max(pair_pct),median_pct=statistics.median(pair_pct),
                paired_bootstrap95=[bs[499],bs[19499]],sign_flip_fraction=p_exact,
                gains_pct=pair_pct))
        result[t]=out
    return result
def one(z):
    warm=z['warm_batches'];b=z['blocks'][warm:]
    n=z['launches'];h=z['wall_ns'];e=z['event_ns']
    t0,t1=z['begin_ns'],z['end_ns'];m=z['meter']
    require(t1-t0==h and b[0][0]==t0 and b[-1][1]==t1 and sum(x[2] for x in b)==e,'times')
    require(z['batch']==4 and len(b)*4==n and all(k>x and 0<t<=k-x for x,k,t in b)
        and all(x[1]<=y[0] for x,y in zip(b,b[1:])),'batch events')
    require(z['readback']['ok'] and z['work']['ops']==OPS and m['hz']==1,'scope')
    ma,mb=m['a'],m['b'];interval=mb-ma
    intersection=min(t1,mb)-max(t0,ma)
    inner=[r for r in b if r[0]>=ma and r[1]<=mb]
    require(0<intersection<=h and len(inner)>=25,'overlap')
    first,last=inner[0][0],inner[-1][1]
    require(last-first>=20*10**9,'inner 20 seconds')
    s=m['samples'];diff=[y['at_ns']-x['at_ns'] for x,y in zip(s,s[1:])]
    mhz=((s[0]['at_ns']-ma)*s[0]['clock']+(mb-s[-1]['at_ns'])*s[-1]['clock']+
         sum(dt*(l['clock']+r['clock'])/2 for dt,l,r in zip(diff,s,s[1:])))/interval
    def q(seq):return rate(len(seq)*4,seq[-1][1]-seq[0][0])
    cut=len(b)//4
    curve=[rate(4,r[1]-r[0]) for r in b]
    return dict(tag=z['tag'],side=z['side'],batches=len(b),wall_tops=rate(n,h),
        wall_s=h*1e-9,event_tops=rate(n,e),host_minus_event_pct=ratio(h,e),
        quarter_start=q(b[:cut]),quarter_end=q(b[-cut:]),peak_batch=max(curve),
        bottom_batch=min(curve),median_batch=statistics.median(curve),
        peak_batch_event=max(rate(4,x[2]) for x in b),seen_target=sum(x>=TARGET for x in curve),
        meter_overlap_pct=intersection*100/h,uncovered_start_ms=max(0,ma-t0)/1e6,
        uncovered_end_ms=max(0,t1-mb)/1e6,max_sample_gap_ms=max(diff)/1e6,
        inner_bat=len(inner),inner_tops=q(inner),inner_seconds=(last-first)*1e-9,
        energy_W=(m['mJ'][1]-m['mJ'][0])*1e6/interval,sm_MHz=mhz,
        approx_ops_per_cycle_sm=rate(n,h)*1e6/(M*mhz),
        same_clock_target_ops_per_cycle_sm=TARGET*1e6/(M*mhz),
        curve=[round(v,3) for v in curve])
def run(base):
    out={}
    for kind in ['raw','or4']:
        path=base/'g1'/'r36'/kind
        q=load(path/'q.json.gz')
        results=[]
        for i,order in enumerate(q['plan']['steady']):
            for k in order:
                w=load(path/f'long_{i}_{k}.json.gz')
                require(w['side']==i and w['tag']==k,'window identity')
                results.append(one(w))
        out[kind]=dict(windows=results,paired=short(q))
    return out
if __name__=='__main__':
    default=root.parent/'r38'
    base=Path(sys.argv[1]) if len(sys.argv)>1 else default
    print(json.dumps(run(base),indent=2,allow_nan=False))
