"""Offline cross-check of relative energy and power observations.
The integral tolerances apply to the readings, not to the underlying rail.
No driver or live API. Keeps the outer and inner clocks separate.
"""
import sys,json,math,gzip
from pathlib import Path
from decimal import Decimal
S=10**9
def need(v,s):
    if not v:raise ValueError(s)
def nat(x):return type(x) is int and 0<=x<2**53
def milli(x):
    need(type(x) in (int,float) and math.isfinite(x) and 0<x<2000,'power')
    y=Decimal(str(x))*1000
    need(y==int(y),'power resolution')
    return int(y)
def range_sum(bounds,weights):
    # A shared timestamp can influence two neighboring terms.
    # Sort each variable by its net coefficient before extremizing.
    coef=[-weights[0]]+[x-y for x,y in zip(weights,weights[1:])]+[weights[-1]]
    need(len(coef)==len(bounds) and sum(coef)==0,'linear form')
    low=high=0
    for c,(a,b) in zip(coef,bounds):
        low+=c*(a if c>=0 else b)
        high+=c*(b if c>=0 else a)
    return low,high
def fit(bounds,powers,mJ,method):
    # Internal timestamps are bounded by completion of an energy read
    # and completion of the following power poll. Project the first
    # and last power to the respective energy endpoints by convention.
    weights=[(x+y if method=='trapezoid' else 2*y) for x,y in zip(powers,powers[1:])]
    lo,hi=range_sum(bounds,weights);target=2*mJ*S
    need(0<lo<=hi and mJ>0,'positive')
    # abs(E / I - 1) <= 0.05, with E and I in the same units.
    return dict(integral_twice_mW_ns=[str(lo),str(hi)],
        within_all=19*hi<=20*target<=21*lo,within_some=19*lo<=20*target<=21*hi)
def validate(samples):
    need(type(samples) is list and len(samples)>=2,'samples')
    for j,r in enumerate(samples):
        need(all(nat(r[k]) for k in ['start_ns','e0_ns','e1_ns','sample_ns','delta_mJ','C','flags']),'data')
        need(r['start_ns']<=r['e0_ns']<=r['e1_ns']<=r['sample_ns'],'order')
        need(r['limit']==r['enforced']==400 and r['C']<63 and not r['flags']&232,'load')
        milli(r['W'])
        if j:need(samples[j-1]['sample_ns']<r['start_ns'] and samples[j-1]['delta_mJ']<=r['delta_mJ'],'time')
def compare(samples,start,end):
    validate(samples)
    need(nat(start) and nat(end) and start<end,'scope')
    i=max((k for k,q in enumerate(samples) if q['e1_ns']<=start),default=-1)
    j=next((k for k,q in enumerate(samples) if q['e0_ns']>=end),None)
    need(i>=0 and j is not None and j>=i+2,'surrounding')
    series=samples[i:j+1]
    m=[milli(r['W']) for r in series]
    inside=[r for r in series if r['e0_ns']>=start and r['e1_ns']<=end]
    need(inside,'inner reads')
    a,b=series[0],series[-1];first=inside[0];last=inside[-1]
    left=(a['e0_ns'],a['e1_ns']);right=(b['e0_ns'],b['e1_ns'])
    times=[left]+[(q['e1_ns'],q['sample_ns']) for q in series[1:-1]]+[right]
    need(all(r[1]<s[0] for r,s in zip(times,times[1:])),'distinct reads')
    outer=b['delta_mJ']-a['delta_mJ'];inner=last['delta_mJ']-first['delta_mJ']
    need(0<=inner<=outer and start<=first['e0_ns'] and end>=last['e1_ns'],'alignment')
    ticks=[t[0]-s[1] for s,t in zip(times,times[1:])]
    gap=max(r['e1_ns']-q['e0_ns'] for q,r in zip(series,series[1:]))
    powgap=max(r['sample_ns']-q['e1_ns'] for q,r in zip(series,series[1:]))
    age=max(q['sample_ns']-q['e0_ns'] for q in (a,b))
    upper=right[1]-left[0];lower=right[0]-left[1]
    reports={k:fit(times,m,outer,k) for k in ('trapezoid','right')}
    elapsed=end-start
    # No extrapolation outside the enclosing cumulative-energy reads.
    # Watts * 1e6 = mJ * 1e12 / ns. Round outwards for published intervals.
    wlo=lambda e,ns:e*10**12//ns
    whi=lambda e,ns:-(-e*10**12//ns)
    observed=lower>=20*S and elapsed>=20*S and max(gap,powgap)<=S
    agreement=all(v['within_all'] for v in reports.values())
    return dict(indices=[i,j],samples=len(series),bracket_ns=[lower,upper],
        wall_ns=elapsed,outside_ns=upper-elapsed,gap_ns=gap,power_gap_ns=powgap,
        endpoint_shift_ns=age,min_separation_ns=min(ticks),bracket_mJ=outer,
        bracket_uW=[wlo(outer,upper),whi(outer,lower)],inner_mJ=inner,
        wall_uW_if_monotone=[wlo(inner,elapsed),whi(outer,elapsed)],
        high_samples=sum(q>400000 for q in m),range_mW=[min(m),max(m)],
        methods=reports,enough_coverage=observed,consistent=agreement if observed else None,
        external_meter=False,qualified=None)
def anchors(d):
    need(d['complete'] is True,'incomplete')
    if 'windows' in d:
        need(len(d['windows'])==4,'paired')
        return [(w['timed'][0][0],w['timed'][-1][1]) for w in d['windows']]
    if d.get('schema')=='E2E-FP4-1':
        need(d['attempted_gpu'] is True and d['mode'] in ('pilot','duration'),'physical device')
        return [(d['origin_ns'],d['origin_ns']+d['elapsed_ns'])]
    rows=d['rows']
    return [(rows[0]['include_start'],rows[-1]['checked_ns'])]
def analyze(blob):
    d=json.loads(gzip.decompress(blob))
    if isinstance(d,list):d=d[0]
    moments=anchors(d)
    return [compare(d['samples'],t,u) for t,u in moments]
def main():
    files=sys.argv[1:] or ('measured.json.gz','paired.json.gz','panel12.json.gz','panel24.json.gz')
    folder=Path.cwd() if sys.argv[1:] else Path(__file__).resolve().parent
    print(json.dumps([analyze((folder/name).read_bytes()) for name in files],sort_keys=True))
if __name__=='__main__':main()
