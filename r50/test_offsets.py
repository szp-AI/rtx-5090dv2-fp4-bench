"""Synthetic exhaustive comparisons of indexed lookup, rounding, coverage and split logic."""
from pathlib import Path
from random import Random
from itertools import combinations,pairwise
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit_offsets as a
count=0
def eq(x,y):
    global count
    if x!=y:raise AssertionError((x,y))
    count+=1
def bad(f,*args):
    try:f(*args)
    except ValueError:eq(1,1);return
    raise AssertionError('not rejected')
def slow(g,j,L,R,med):
    valid=[2*(d-c)<=3*med for k,v in enumerate(g) if k!=j for c,d in pairwise(v) if c>=L and d<=R]
    return any(valid),bool(valid)
def direct(first,second,counts,minimum):
    z=[0]*4
    for i,j in combinations(range(len(first)),2):
        if not all(x[k]>=minimum for x in counts for k in [i,j]):continue
        idx=0
        for mat in first,second:
            idx=2*idx+int(mat[i][j]+mat[j][i]!=0)
        z[idx]+=1
    return z
def directed(x,y,n):
    m=[0]*5
    for i in range(len(x)):
        if n[0][i]<4 or n[1][i]<4:continue
        m[0]+=1
        for j,k in combinations(range(len(x)),2):
            if i in [j,k] or bool(x[i][j])==bool(x[i][k]):continue
            u,v=(j,k) if x[i][j] else (k,j)
            if y[i][u]:m[4 if y[i][v] else 1]+=1
            else:m[2 if y[i][v] else 3]+=1
    return m
for length in range(12,73):
    left=331;right=left+length
    L,R=a.central(left,right)
    eq(list(range(L,R+1)),[p for p in range(left,right+1) if 4*min(p-left,right-p)>=length])
for u,b,k in [(10,20,0),(11,20,-1),(12,20,1),(10,21,0),(11,21,-1),(12,21,-1),(13,21,1)]:
    eq(a.split_at(u-2,u,b),k)
g=[[7,12,19],[7,12,22]]+[[99,113] for _ in range(6)]
q=a.build(g,4)
for skip in range(8):eq(a.query(q,skip,7,12),(True,True))
eq(a.query(q,0,12,22),(False,True))
eq(a.query(q,0,13,22),(False,False))
eq(a.query(q,7,7,11),(False,False))
eq(a.query(q,4,114,200),(False,False))
eq(a.query(a.build([[1,7]]*8,4),4,1,7),(True,True))
bad(a.build,[[2,1]]*8,2)
bad(a.build,[[3,3]]*8,4)
bad(a.build,[[0,1]]*7,5)
bad(a.build,[[0]]*8,2)
bad(a.build,[[1,3]]*8,0)
rng=Random(507711)
for _ in range(96):
    g=[]
    for j in range(8):
        row=[rng.randrange(8)]
        for t in range(15):row.append(row[-1]+rng.randint(1,29))
        g.append(row)
    med=rng.randint(2,18);q=a.build(g,med)
    for b in range(16):
        L=rng.randint(0,300);R=L+rng.randint(0,80)
        for j in range(8):eq(a.query(q,j,L,R),slow(g,j,L,R,med))
    rng.shuffle(g)
for _ in range(210):
    n=rng.randrange(2,19)
    counts=[[rng.randrange(15) for _ in range(n)] for h in range(2)]
    x,y=[[[rng.choice([0,0,1,2]) if i!=j else 0 for j in range(n)] for i in range(n)] for t in range(2)]
    for u in [1,4,8]:
        eq(a.panel(n,counts,x,y,u),direct(x,y,counts,u))
    eq(a.same_source(n,counts,x,y),directed(x,y,counts))
print('PASS',count,'boundary and differential checks')
