"""Time-uniform upper bounds on modeled expected PRL receipts.
Descriptive input is local journal data only. Never a daily grade or pool statement.
"""
from pathlib import Path
from fractions import Fraction as Q
from functools import lru_cache
import sys,json
ROOT=Path(__file__).resolve().parent
D=10**24
W=1<<53
T=3590
MAXH=19
CLASSES=(1,2,4,8)
def need(ok,s):
    if not ok:raise ValueError(s)
def number(v):return type(v)is int and v>=0
def encode(d):return json.dumps(d,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')
def log_bounds(a,b):
    """atanh series for log(a/b), with positive geometric tail."""
    z=Q(a-b,a+b);need(0<z<=Q(1,3),'log range')
    low=2*sum(z**k/k for k in range(1,73,2))
    return low,low+2*z**73/(73*(1-z*z))
@lru_cache(maxsize=1)
def coefficients():
    a=log_bounds(400,283)
    b=[6*x+2*y for x,y in zip(log_bounds(2,1),log_bounds(5,4))]
    def exact(q):
        lo,hi=q
        short=int(lo*D)
        need(short<lo*D<hi*D<short+1,'log enclosure')
        return short
    return exact(a),exact(b)
def floorq(n,d):return n//d
def ceilq(n,d):return -((-n)//d)
def stable(pair):
    need(pair[0]==pair[1],'rounding ambiguity')
    return pair[0]
def boundary(i,c):
    """Largest nonnegative cumulative count crossing the 1:100 boundary."""
    need(number(i) and 1<=i<=MAXH and number(c)and c in CLASSES,'checkpoint')
    L,B=coefficients()
    return stable([max(-1,(D*117*T*i*10**12-c*(B+j)*W)//((L+j)*W))for j in (0,1)])
def evaluate(i,c,k):
    """All displayed rates are rounded up, all orders of evidence down."""
    need(number(k),'count')
    critical=boundary(i,c)
    L,B=coefficients()
    up=[];power=[]
    for j in (0,1):
        m=(L+j)*k
        h=(B+j)*c
        up.append(ceilq((m+h)*400*W*100,D*117*T*i*10**12))
        power.append(max(0,floorq(2*(D*117*T*i*10**12-m*W),h*W)))
    upper=stable(up)
    exponent=stable(power)
    hit=k<=critical
    need(hit==(upper<=40000)==(exponent>=2),'crossing agreement')
    return dict(c=c,limit=critical,upper_centi_th=upper,log10_floor=exponent,crossed=hit)
def protocol():
    L,B=coefficients()
    return dict(schema='prl-count-monitor-1',work=str(W),target=400,reference=283,seconds_per_hour=T,
        max_hours=MAXH,primary=8,sizes=list(CLASSES),inverse_risk=100,
        denominator=str(D),log_ratio_floor=str(L),log_threshold_floor=str(B),
        steps=[dict(hour=i,maximum=[boundary(i,c)for c in CLASSES])for i in range(1,MAXH+1)],
        credit=['accepted','stale','invalid','errors'],hard_stop=True,grade=None)
def series(rows):
    need(type(rows)is list and len(rows)<=MAXH,'prefix')
    history=[];total=accepted=0
    crossed={str(c):None for c in CLASSES}
    stopped=None
    for i,row in enumerate(rows,1):
        if row is None:
            need(i==len(rows),'no restarts')
            stopped=i
            break
        need(type(row)is list and len(row)==4 and all(number(v)for v in row),'counts')
        accepted+=row[0];total+=sum(row)
        tests=[evaluate(i,c,total)for c in CLASSES]
        for v in tests:
            if v['crossed'] and crossed[str(v['c'])]is None:crossed[str(v['c'])]=i
        history.append(dict(step=i,accepted=accepted,credited=total,tests=tests))
    return dict(schema='prl-count-prefix-1',credited=total,accepted=accepted,first_crossing=crossed,
                covered=len(history),stopped_before=stopped,history=history,grade=None,settlement=None)
def test():
    tested=0
    for i in range(1,MAXH+1):
        last=None
        for c in CLASSES:
            cut=boundary(i,c)
            if last is not None:need(cut<=last,'grouped boundary')
            last=cut
            for k in [0,max(0,cut-1),cut,cut+1,cut+2,i*160]:
                v=evaluate(i,c,k);tested+=1
                need(v['crossed']==(k<=cut),'off by one')
    sample=series([[98,1,0,1]]*8+[None])
    need(sample['covered']==8 and sample['stopped_before']==9 and sample['credited']==800,'stopped')
    invalid=[0,[[1,0,False,1]],[[0,-1,2,0]],[[]],[None,[1,0,0,0]],[[0]*4]*20]
    for x in invalid:
        try:series(x)
        except ValueError:pass
        else:raise ValueError('invalid series')
    return tested,len(invalid)
if __name__=='__main__':
    table=ROOT/'prl_expect.json';q=protocol()
    if sys.argv[1:]==['--freeze']:
        with table.open('xb')as f:f.write(encode(q))
    need(table.read_bytes()==encode(q),'thresholds')
    print('Analytical only',test(),q['steps'][-1])
