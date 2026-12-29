"""Offline R61 analysis. Reproduce the fixed decision before any extra comparisons."""
from pathlib import Path
from fractions import Fraction
import hashlib,json,sys,gzip
here=Path(__file__).resolve().parent
release=here.parent if (here.parent/'r61').is_dir() else here.parent/'release'
core=release/'r61'
def need(x,label):
    if not x:raise ValueError(label)
def sha(s):return hashlib.sha256(s).hexdigest()
def load(f,h):
    b=f.read_bytes()
    need(sha(b)==h,'inputs '+f.name)
    return b
anchor='1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542'
for line in load(core/'SHA256SUMS',anchor).decode('ascii').splitlines():
    h,path=line.split('  ')
    load(core/path,h)
sys.path.insert(0,str(core))
import protocol as p,review,balance
def static(plan):
    data=json.loads(load(here/'chains.json','4d3f13eebc451ab23ebdddcc90d03ccdfbd5a78887d465ab2cf07ef2329f3b06'))
    need(set(data)==set(plan['arms']),'chains')
    for k,g in plan['arms'].items():
        x=data[k]
        grid=g['grid']*g['nt']//32
        q=k=='q0';pairs=16 if q else 4
        u=16 if q else g['case'][1]
        distances={int(a):b for a,b in x['instruction_distance'].items()}
        need(x['grid_chains']==grid*pairs==32640 and x['pairs']==x['carry']==pairs,'grid')
        need(x['matrix']==sum(distances.values())==pairs*u and x['repeats']==u,'matrix')
        need(sum(a*b for a,b in distances.items())==pairs*(pairs*u+(8 if q else 7)),'loop length')
        need(x['output_scalars']==pairs*4 and x['stores_exact'] and x['missing']==x['extra']==0,'writes')
        need(x['reuse']==([0,16,0,0,254] if q else [0,2*u-1,0,0,4*u-2]),'reuse')
        need(x['changed']==(8 if q else 0),'register changes')
        need(grid*x['matrix']*(65536//u)*32768==p.OPS,'operations')
    return data
def block(rows,tags,clock):
    # A fixed amount per tag, never an unweighted average of reciprocals.
    split={k:[r for r in rows if r['tag']==k] for k in tags}
    need(len({len(t) for t in split.values()})==1 and
         sum(len(t) for t in split.values())==len(rows),'totals')
    ret={}
    for k,t in split.items():
        n=sum(r['count'] for r in t)
        measured=sum(r[clock] for r in t)
        checked=sum(r['checked_ns']-r['include_start'] for r in t)
        ret[k]=dict(n=n,ns=measured,TOPS=float(p.speed(t,clock)),verified_ns=checked,
            with_readback_TOPS=n*p.OPS/(1000*checked),best_batch=float(max(p.speed([r],clock) for r in t)))
    return ret
def per_input(part,pick,timer):
    tags=['q0','q0_repeat',pick]
    results=[]
    for j in range(3,9):
        rows=[r for r in part if r['index']==j]
        q=block(rows,tags,timer)
        need(len(rows)==6 and q[pick]['n']==8,'holdout repetitions')
        z,b,c=q[pick]['ns'],q['q0']['ns'],q['q0_repeat']['ns']
        results.append(dict(index=j,ns=[b,c,z],ratio=b/z,control2_ratio=c/z,
            faster_than_both=z<min(b,c),above_both_line=25561*z<25000*min(b,c)))
    return results
def report(plan,record):
    v=review.validate(plan,record)
    for key,b in record['device_capacity'].items():
        a=plan['arms'][key]
        need(b*a['nt']*a['reg']<=65536,'register budget')
    pick=record['winner'];rows=record['rows']
    screen=[r for r in rows if r['phase']=='screen']
    hold=[r for r in rows if r['phase']=='holdout']
    screen_tags=sorted(set(r['tag'] for r in screen))
    spots={k:[i%11+1 for i,x in enumerate(screen) if x['tag']==k] for k in screen_tags}
    need(spots['c8x128']==[6]*4 and {k for k,t in spots.items() if len(set(t))==1}=={'c8x128'},'position audit')
    extra={}
    for timer in p.TIMERS:
        holdout=block(hold,['q0','q0_repeat',pick],timer)
        screened=block(screen,screen_tags,timer)
        v1,v2=v['result']['scores']['screen'][timer],v['result']['scores']['holdout'][timer]
        need(v1[-1]['rate']=={k:b['TOPS'] for k,b in screened.items()} and
            v2[-1]['rate']=={k:b['TOPS'] for k,b in holdout.items()},'independent grouping')
        tests=per_input(hold,pick,timer)
        seats=[x[timer]['picked_ratio'] for x in v['positions'].values()]
        cart=[r['ratio'] for r in tests]
        extra[timer]=dict(screen=screened,holdout=holdout,by_input=tests,
              faster_both_count=sum(t['faster_than_both'] for t in tests),
              above_both_line_count=sum(t['above_both_line'] for t in tests),
              position_bounds=[min(seats),max(seats)],input_bounds=[min(cart),max(cart)])
    readouts=review.retries(record['samples'],record['rechecks'])
    def values(t):return [r[t] for r in readouts]
    observed=dict(configured=sorted(set(values('limit'))),enforced=sorted(set(values('enforced'))),
            thermal_flags=sum(bool(v&232) for v in values('flags')),soft_flags=sum(bool(v&4) for v in values('flags')),
            source_sha256=anchor)
    return dict(**v,screen_positions=spots,metrics=extra,power_limits=observed,
             continuous_test=False,power_certified=False)
if __name__=='__main__':
    plan=review.frozen()
    chains=static(plan)
    if sys.argv[1:]==['--host']:
        print(json.dumps(dict(images=len(chains),grid_chains=32640,device_run=False)))
    else:
        raw=Path(sys.argv[1]) if len(sys.argv)==2 else here/'measured.json.gz'
        out=report(plan,json.loads(gzip.decompress(raw.read_bytes())))
        paired=raw.with_name('paired.json.gz')
        out['evidence_sha256']=sha(raw.read_bytes())
        out['paired_sha256']=sha(paired.read_bytes())
        out['confirmation']=balance.verify_files(raw,paired)
        need(out['confirmation']['pick']==out['result']['selected'],'paired selection')
        print(json.dumps(out,sort_keys=True,allow_nan=False,separators=(',',':')))
