"""Audit only the first (stopped) synthetic control, using the standard library."""
from pathlib import Path
from itertools import accumulate
from statistics import median
import gzip,hashlib,math,json,sys
base=Path(__file__).resolve().parent
def need(v,why):
    if not v:raise ValueError(why)
def fixed(p,h):
    need(not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==h,p.name)
def load():
    fixed(base/'protocol.json','dceca9e43e3454c89e6d8bab22974dfcfd3cf43415830cdc7e6532a7cc0856a3')
    p=json.loads((base/'protocol.json').read_bytes())
    fixed(base/'acquire.py',p['acquire_sha256'])
    fixed(base/'calibration.json.gz','e0ac2fde0eb620926f5b2dffdfd3d633b999a8a221436460541b9f6e2d969937')
    return p,json.loads(gzip.decompress((base/'calibration.json.gz').read_bytes()))
def health(sample):
    need(len(sample)==6 and all(type(x) in (int,float) and math.isfinite(x) for x in sample),'watch values')
    limit,c,w,mhz,u,flags=sample
    need(limit==400 and 0<c<63 and 0<w<1000 and 0<mhz<10000 and 0<=u<=100 and
         type(flags) is int and flags>=0 and not flags&232,'guard')
def validate(p,q):
    fields='buffer_bytes capacity case complete completed configs first first_inverted ms overflow period populated post pre program reason sequence shared stopped warm bins checks'
    need(set(q)==set(fields.split()) and q['complete'] is False and q['stopped']=='H_total' and
         q['program']==p['acquire_sha256'] and q['case']=='fp4' and q['sequence']=='EAHJQGhjT','scope')
    need(set(q['configs'])==set(p['groups']) and all(s==(2424 if k=='T' else 2472)
         for k,s in q['configs'].items()) and q['shared']==82944,'plan')
    cases=[[v,0,0,0] for v in p['controls']]+[['fp4',s,*w] for s in p['seeds'] for w in p['layouts']]
    cases += [['int8',s,4,1] for s in p['seeds']]
    need([x[:-1] for x in q['warm']]==cases and all(0<x[-1]<150 for x in q['warm']),'warm-up')
    health(q['pre']);health(q['post'])
    need(len(q['checks'])==14,'health count')
    prev=-1
    for m,obs,desktop,other,mixed in q['checks']:
        health(obs)
        need(type(m) is int and m>prev and 0<=other<.5 and 0<=desktop<35 and mixed==0,'load')
        prev=m
    v=q['bins'];f=q['first']
    need(q['overflow']==0 and q['reason']==2 and 0<q['ms']<150 and q['buffer_bytes']==85643300 and
         q['populated']==q['completed']==1+len(v)==318<q['capacity']==896,'decode')
    need(q['period']==p['nominal_bin_ns'] and q['first_inverted'] is True and len(f)==9,'first sample')
    need(all(len(row)==10 and all(type(x) is int and 0<=x<10**12 for x in row) and
         0<row[1] and row[2]<=row[1] for row in [[0]+f]+v),'counter shape')
    need(all(abs(x[0]-q['period'])<=p['bin_ns_tolerance'] for x in v),'duration')
    need(f[2]==f[3]==f[8]==0 and all(r[4]==r[8]==0 and r[5]==r[7] for r in [[0]+f]+v),'other counters')
    goal=p['tensor_per_matrix']
    need(goal==170*8*2048*128 and p['instruction_ops']['fp4']==32768,'workload')
    totals=[sum(x) for x in zip(*([f]+[row[1:] for row in v]))]
    h,j,t=totals[2],totals[3],totals[8]
    need(h!=goal and h==356515276 and j==0 and t==goal,'stopping condition')
    return totals
def start(v):
    i=next(i for i,r in enumerate(v) if 100*r[2]>=99*r[1])
    return sum(r[0] for r in v[:i])-sum(r[0]*r[2]/r[1] for r in v[max(0,i-2):i])
def ratios(rows):
    out=dict(n=len(rows),ns=sum(z[0] for z in rows))
    for name,m,n,k in [('T_A',9,2,1),('H_A',3,2,1),('Q_A',5,2,1),('Q_T',5,9,1),
                       ('G_A',6,2,1),('GHz_proxy',1,0,170),('logical_TOPS',9,0,1000/32768)]:
        pairs=[(r[m],r[n]*k) for r in rows]
        # Ratios with a zero denominator have no finite per-bin observation.
        # Keep both sums over ALL selected bins for the aggregate ratio.
        obs=[a/b for a,b in pairs if b>0]
        out[name]=[median(obs),sum(a for a,b in pairs)/sum(b for a,b in pairs),len(obs)]
    return out
def summarize(p,q):
    totals=validate(p,q)
    v=q['bins']
    errors=[r[3]+r[4]-r[9] for r in v]
    partial=list(accumulate(errors,initial=0))
    result=dict(planned=sum(p['group_rows']),measured=1,passed=0,ready_observations=0,complete=False,
        warm_count=len(q['warm']),event_ms=q['ms'],event_TOPS=totals[8]*32768/(q['ms']*1e9),
        totals=dict(zip(q['sequence'],totals)),timed_bins=len(v),error=partial[-1],
        error_ppm=partial[-1]*10**6/totals[8],mismatch=sum(d!=0 for d in errors),
        l1=sum(map(abs,errors)),difference_range=[min(errors),max(errors)],
        cumulative_range=[min(partial),max(partial)],onset_ns=start(v),sensitivity=[])
    ends=list(accumulate((r[0] for r in v),initial=0))
    for shift in p['sensitivity_shift_ns']:
        times=[(a+b)/2-start(v)-shift for a,b in zip(ends,ends[1:])]
        active=[(t,r) for t,r in zip(times,v) if 100*r[2]>=p['active_min_percent']*r[1]]
        early=ratios([r for t,r in active if p['early_ns'][0]<=t<p['early_ns'][1]])
        late=ratios([r for t,r in active if t>=p['late_ns']])
        result['sensitivity'].append(dict(shift_ns=shift,early=early,late=late))
    folder=base.parent/'r55'
    fixed(folder/'intervals.py','943d2ec52023c6bb7dbd8508af71622a9eced6b8824f0bda1b13bad76c8d5d83')
    sys.path.insert(0,str(folder))
    from intervals import sweep
    result['bound']=sweep([[r[0],r[9]] for r in v])
    return result
def run():return summarize(*load())
if __name__=='__main__':print(json.dumps(run(),allow_nan=False,separators=(',',':')))
