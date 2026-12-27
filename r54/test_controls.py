"""Counterexamples, boundary conditions and exhaustive small timing intervals."""
from pathlib import Path
from copy import deepcopy
from fractions import Fraction
from statistics import quantiles
from random import Random
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import reconcile as a
count=0
def equal(x,y):
    global count
    if x!=y:raise AssertionError((x,y))
    count+=1
def reject(f,*args):
    try:f(*args)
    except ValueError:equal(True,True);return
    raise AssertionError('bad input')
base=dict(rows=[[0]*4 for i in range(8)],difficulty=2097152,columns=list(a.FIELDS),seconds=21600)
equal(a.rate(3836,a.DAY)<400*10**12<=a.rate(3837,a.DAY),True)
equal(a.minimum(a.DAY),3837)
equal(a.minimum(2*a.DAY),7674)
equal(a.proof(base)['excluded'],True)
for field,value in [('seconds',21601),('columns',a.FIELDS[::-1]),('difficulty',1),('rows',base['rows'][1:])]:
    reject(a.proof,{**base,field:value})
for v in (True,-1,3.0,'8',None,[]):
    d=deepcopy(base);d['rows'][-1][1]=v;reject(a.proof,d)
for i in range(8):
    d=deepcopy(base)
    d['rows'][i][0]=3836
    equal(a.proof(d)['excluded'],True)
    d['rows'][i][1]=1
    equal(a.proof(d)['excluded'],False)
def data(t):
    return [dict(reports=[[0],[2*a.DAY]],events=[[j,'accepted'] for j in t])]
rows,peak=a.reconstruct(data([0,1,21600,21601,a.DAY,a.DAY,a.DAY+1,2*a.DAY,2*a.DAY+1]))
equal([x[0] for x in rows['rows']],[2,1,0,2,1,0,0,1])
equal(peak,5)
reject(a.reconstruct,data([6,3]))
reject(a.reconstruct,[dict(reports=[[0],[a.DAY]],events=[])])
for x in range(1,65):
    for y in range(1,120):
        equal(a.oracle(x,y),min(a.err(x,y,d) for d in range(x+1)))
        equal(a.err(x,y,-10000),abs(x-2*y))
        equal(a.err(x,y,x+10000),2*abs(x-y))
rng=Random(54)
for i in range(3,193):
    q=sorted(rng.randrange(0,800000) for _ in range(i))
    exact=quantiles([Fraction(v,2) for v in q],n=100,method='inclusive')
    for p in [50,95,99]:equal(a.quant(q,p),exact[p-1]*200)
equal(a.stats([[2000,2001,0,1999]])['hit'],3)
equal(a.stats([[2000,2001,0,1999]])['group_misses'],[0,1,0,0,0])
print('PASS',count,'coverage and model checks')
