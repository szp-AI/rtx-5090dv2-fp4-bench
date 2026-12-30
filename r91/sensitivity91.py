"""Tight scalar sensitivities for the synthetic schedule, not device bounds."""
from pathlib import Path
from collections import Counter
import json,sys,itertools
sys.path.insert(0,str(Path(__file__).resolve().parent))
from match91 import positions,SLOTS,COEF,enc,contrast,limits,rule,HERE,need
LAGS=(12,13,17,18,22,23,24,30,32)
def exposure(k,width,h,b):
    q=list(positions(k,width))
    # Explicit synthetic warm-up; H > 12 can depend on this choice.
    past=list(range(8))*4
    factors=Counter()
    seen=[]
    for i in range(0,len(q),24):
        arm=q[i+23][-1]
        scale=int(arm==b)-int(arm==k)
        for _,_,_,slot,x in q[i:i+24]:
            if slot in SLOTS and scale:
                weight=scale*COEF[SLOTS.index(slot)]
                history=tuple(past[-h:])
                factors[history]+=weight
                seen.append((history,weight))
            past.append(x)
    upper=sum(map(abs,factors.values()))
    # One table, a function only of the previous h labels, attaining the
    # upper bound for this specific pooled candidate/control contrast.
    actual=sum(w*(1 if factors[a]>=0 else -1) for a,w in seen)
    need(upper==actual and sum(factors.values())==0,'sharp coefficient bound')
    return upper
def generate():
    rows=[]
    for h in LAGS:
        values=[exposure(k,w,h,b) for k in range(2,8) for w in (64,128,256) for b in (0,1)]
        rows.append(dict(lag=h,peak=max(values),low=min(values),pairs=values))
    need(rows[0]['peak']==0 and rows[2]['peak']*1000000<900*650000<=rows[3]['low']*1000000,'lag sensitivity')
    need(all(all(x<=y for x,y in zip(a['pairs'],b['pairs'])) for a,b in zip(rows,rows[1:])),'nested contexts')
    return dict(synthetic=True,device=False,warm=list(range(8))*4,denominator=25*36,independent_tables=True,rows=rows)
def tests():
    n=0
    # Every deletion minimum is checked against all explicit subsets, including
    # ties, a negative value and a non-divisible numerator.
    for q in itertools.product([-17,0,16250000,17000001],repeat=6):
        v=limits(q)
        for removed in range(3):
            exact=min(sum(z)//(25*len(z)) for z in itertools.combinations(q,6-removed))
            need(v[removed]==exact,'deletion mean');n+=1
    x=rule()['first_bounded_error_ns']
    for bound in (x-1,x):
        a=[30500000]*24;b=a[:]
        for k,w in zip(SLOTS,COEF):
            a[k]+=(bound if w>0 else -bound)
            b[k]-=(bound if w>0 else -bound)
        gap=contrast(a)-contrast(b)
        need(gap==144*bound and (gap>=650000*25)==(bound==x),'noise boundary')
    return n
def main():
    raw=enc(generate())+b'\n';p=HERE/'sensitivity91.json'
    if sys.argv[1:]==['--record']:
        with p.open('xb') as f:f.write(raw)
    else:need(not sys.argv[1:],'mode')
    need(p.read_bytes()==raw,'sensitivity output')
    print('Saturating one-contrast tables',36*len(LAGS),'exact deletion minima',tests())
if __name__=='__main__':main()
