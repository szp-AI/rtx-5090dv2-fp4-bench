"""Rational reconstruction of the repeated-predecessor screen."""
from pathlib import Path
from fractions import Fraction as F
from math import lcm
from itertools import combinations
from hashlib import sha256
import json,sys
ROOT=Path(__file__).resolve().parent
ORDER=(0,2,3,4,5,7,1,6)
OLD=(0,1,7,2,6,3,5,4)
LEVELS=8
N=48
def need(ok,msg):
    if not ok:raise ValueError(msg)
def enc(v):return json.dumps(v,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')
def labels(layout):
    need(sorted(layout)==list(range(8)) and layout[0]==0,'layout')
    return [(offset+c)%8 for offset in range(8) for c in layout]
def observations(layout):
    b=labels(layout)
    return [(r,c,b[i-2],b[i-1],b[i]) for i in range(64) for r,c in [divmod(i,8)] if c>=2]
def design(layout):
    cases=observations(layout)
    pairs=sorted(set((a,b) for _,_,a,b,_ in cases))
    return [[int((a,b)==k) for k in pairs]+[int(r==k) for k in range(1,8)]+
           [int(c==k) for k in range(3,8)]+[int(t==k) for k in range(1,8)] for r,c,a,b,t in cases]
def independent(rows):
    basis={}
    for i,row in enumerate(rows):
        v=list(map(F,row))
        for j in range(len(v)):
            if not v[j]:continue
            a=v[j]
            if j in basis:
                v=[x-a*y for x,y in zip(v,basis[j][1],strict=True)]
            else:
                basis[j]=i,[x/a for x in v]
                break
    return sorted(m for m,_ in basis.values())
def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))
def transpose(x):return [list(col) for col in zip(*x,strict=True)]
def mul(left,right):
    b=transpose(right)
    return [[dot(row,col) for col in b] for row in left]
def solve(x):
    # Reduce [X'X | X'] using rational arithmetic.
    z=transpose(x)
    rows=[[F(v) for v in a+b] for a,b in zip(mul(z,x),z,strict=True)]
    n=len(rows)
    for k in range(n):
        i=next(i for i in range(k,n) if rows[i][k])
        rows[k],rows[i]=rows[i],rows[k]
        pivot=rows[k][k];rows[k]=[v/pivot for v in rows[k]]
        for j in range(n):
            if k!=j and rows[j][k]:
                factor=rows[j][k]
                rows[j]=[s-factor*t for s,t in zip(rows[j],rows[k],strict=True)]
    ans=[r[n:] for r in rows]
    common=lcm(*(w.denominator for row in ans for w in row))
    return common,[[int(t*common) for t in row] for row in ans]
def ab(v):return max(map(abs,v))
def certificate():
    z=design(ORDER)
    active=independent(transpose(z))
    none=independent(transpose(design(OLD))[:-7])
    need(len(none)==48 and len(active)==34 and active[-7:]==list(range(len(z[0])-7,len(z[0]))),'estimability')
    x=[[row[i] for i in active] for row in z]
    d,b=solve(x)
    p=mul(x,b)
    need(mul(b,x)==[[d*int(i==j) for j in range(34)] for i in range(34)],'left inverse')
    need(p==transpose(p) and mul(p,z)==[[d*v for v in row] for row in z],'residual orthogonality')
    diag=[p[i][i] for i in range(N)]
    need(sum(diag)==34*d and 0<min(diag)<=max(diag)<d,'drop one')
    drops=[(d-diag[i])*(d-diag[j])-p[i][j]**2 for i,j in combinations(range(N),2)]
    need(len(drops)==1128 and min(drops)>0,'two missing observations')
    weight=[[0]*N]+b[-7:]
    price=[];peak=[];mass=[];drop=[];repair=0
    for a,m in combinations(range(8),2):
        w=[r-s for r,s in zip(weight[a],weight[m],strict=True)]
        need(mul([w],z)[0]==[0]*(len(z[0])-7)+[d*(int(a==i)-int(m==i)) for i in range(1,8)],'full')
        price.append(F(dot(w,w),d*d));peak.append(F(ab(w),d));mass.append(F(sum(map(abs,w)),d))
        for k in range(N):
            # Beta(-k) = Beta - (X'X)^-1 x_k e_k / (1-h_kk).
            base=d-diag[k]
            reduced=[u*base-w[k]*(int(k==i)*d-p[k][i]) for i,u in enumerate(w)]
            need(reduced[k]==0 and mul([reduced],z)[0]==[v*base for v in mul([w],z)[0]],'direct removal')
            drop.append(F(dot(reduced,reduced),(d*base)**2));repair+=1
    need(repair==1344 and max(ab(r) for r in b)<2**53 and d<2**53,'coverage')
    return dict(layout=ORDER,old=OLD,kept=active,scale=d,inverse=b,hat=diag,
        rank=34,nuisance_rank=27,old_nuisance_rank=48,contrasts=len(price),deletions=repair,
        pairs_deleted=len(drops),min_determinant=str(F(min(drops),d*d)),
        variance=str(max(price)),single=str(max(peak)),absolute_sum=str(max(mass)),
        deletion_variance=str(max(drop)),leverage=str(F(max(diag),d)),device=False)
def export():
    obj=certificate();f=ROOT/'certificate87.json'
    b=enc(obj)+b'\n'
    if sys.argv[1:]==['--create']:
        with f.open('xb') as h:h.write(b)
    else:need(sys.argv[1:]==['--verify'],'mode')
    need(f.read_bytes()==b,'certificate')
    print(sha256(b).hexdigest(),{k:v for k,v in obj.items() if k not in ('inverse','kept','hat','old','layout')})
if __name__=='__main__':export()
