"""R143 necessary block-residence time inequalities. No block times measured here."""
from pathlib import Path
from fractions import Fraction as F
from itertools import product
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import two_intervals as t
from two_intervals import need,encode,read,sha,OPS,BUDGET
PIN='f5c841c4922aca5f77d121d2b2b0158430afa5c05997598067c422fa8e5009ef'
CAT={'q0':(510,128,134),'a60':(170,256,172),'a69':(170,256,182),'xv32O3':(170,256,190)}
REPORT=HERE/'two_capacity.json'
def cost(k):return CAT[k][1]*CAT[k][2]
def floor(v):return v.numerator//v.denominator
def rat(v):return [str(v.numerator),str(v.denominator)]
def solve(key,d):
    allowed=[(a,q)for a,q in product(range(7),repeat=2)
      if a*cost(key)+q*cost('q0')<=65536 and 8*a+4*q<=48]
    # q counts blocks, not complete q0 jobs. Every q0 job has 3 blocks per SM on average.
    top=max(a for a,q in allowed)
    b=max(q for a,q in allowed)
    other=max(q for a,q in allowed if a)
    need(top==1 and b==3 and other in (0,1),'occupancy patterns')
    price=b-other
    need(all(a*price+q<=3 for a,q in allowed),'valid cost plane')
    factor=max(F(a*3+q,3)for a,q in allowed)
    # If the two per-block lower bounds both equal d, any mix of n jobs
    # including x candidates has duration >= d*max(x, n-x+price*x/3).
    quartet=[max(3*i,3*(4-i)+price*i)for i in range(5)]
    for n in range(1,257):
        for i in range(n+1):
            need(F(3*n,max(3*i,3*(n-i)+price*i))<=factor,'mixture envelope')
    # If q0 blocks still cost d, a packet of 3 candidates and one q0
    # must satisfy 3*A <= BUDGET and d+price*A <= BUDGET.
    upper=min(BUDGET//3,(BUDGET-d)//price)
    need(max(3*upper,d+price*upper)<=BUDGET<max(3*(upper+1),d+price*(upper+1)),'boundary')
    # With arbitrary counts, even the fullest mixed pattern has rate at
    # most OPS*(1/A+other/(3*d)); this may require a different mix.
    limit=floor(F(OPS,1)/(t.GOAL*1000-F(other*OPS,3*d)))
    return dict(geometry=list(CAT[key]),registers=[cost(key),cost(key)+cost('q0')],
      feasible=[list(x)for x in allowed],weight=price,max_factor=rat(factor),
      quartet_in_thirds=quartet,fixed_max_candidate_ns=upper,any_mix_max_candidate_ns=limit,
      max_milli_tops=floor(factor*OPS/d))
def checked():
    base=t.threshold()
    return dict(schema='r143-resource-1',r143=PIN,reference=list(CAT['q0']),unit_ops=OPS,
        modeled_min_ns=base['best_one_ns'],target_ns=BUDGET,measurement=None,
        programs={k:solve(k,base['best_one_ns'])for k in list(CAT)[1:]})
def source(path):
    f=path/'r143/plan143.json'
    need(sha(f.read_bytes())==PIN,'R143 plan')
    q=read(f)
    need(q['packet_ops']==4*OPS and q['version']==143 and set(q['arms'])==set(CAT),'four independent jobs')
    for k,row in q['arms'].items():
        need(CAT[k]==tuple(row[j]for j in ('grid','nt','reg')) and row['min_registers']==cost(k),'resource input')
        if k!='q0':need(q['registers'][k]==cost(k)+cost('q0'),'paired registers')
if __name__=='__main__':
    doc=checked()
    if sys.argv[1:]:source(Path(sys.argv[1]))
    if sys.argv[2:]==['--freeze']:
        with REPORT.open('xb')as f:f.write(encode(doc))
    need(encode(doc)==REPORT.read_bytes(),'conditional model')
    for k,r in doc['programs'].items():print(k,r['feasible'],r['quartet_in_thirds'],r['fixed_max_candidate_ns'],r['any_mix_max_candidate_ns'])
