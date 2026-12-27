"""Rotation and translation invariants, direct counting, tie and split checks."""
from pathlib import Path
from random import Random
from itertools import pairwise
from statistics import median
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import neighbors as a
n=0
def eq(x,y):
    global n
    if x!=y:raise AssertionError((x,y))
    n+=1
def bad(f,*args):
    try:f(*args)
    except ValueError:eq(True,True);return
    raise AssertionError('bad input accepted')
def naive(seq,skip,L,R,m):
    j={j for j,v in enumerate(seq) for c,d in pairwise(v) if L<=c<d<=R and 2*(d-c)<=3*m}
    return int(bool(j-{skip})),int(bool(j))
def rot(q,t):return q[t:]+q[:t]
def endpoints(starts,spans):
    return [[[v+q,v+q+spans[i]+q] for q in range(8)] for i,v in enumerate(starts)]
eq(a.med2([0,8,3,5,1,9,10,6]),11)
eq(a.med2([5]*8),10)
bad(a.med2,[1]*7)
bad(a.endpoints,[[[0,2]]])
bad(a.endpoints,[[[6,5]]*8]*170)
bad(a.signature,[0]*171)
bad(a.pool,[],30,2)
bad(a.pool,[],0,53)
eq(a.signature([1]*170)['rank'],[1,85])
eq(a.best([4]*170,1),None)
eq(a.hold([0]*170,[0]*170),[[0,0,0]]*34)
eq(a.hit([[0,9]]+[[0,15]]*7,0,0,9,6),(0,1))
eq(a.hit([[0,9]]+[[0,15]]*7,7,0,9,6),(1,1))
eq(a.hit([[0,9]]*8,0,0,8,6),(0,0))
eq(a.hit([[0,10]]*8,0,0,10,6),(0,0))
eq(a.hit([[0,2,9]]*8,0,1,9,6),(1,1))
for k in range(170):eq((77*53*k)%170,k)
for shift,(p,q) in enumerate(a.FOLDS):
    eq(len(p),80);eq(len(q),80)
    used=lambda group:{i for j in group for i in (j,(j+1)%170)}
    eq(used(p)&used(q),set());eq(used(p)|used(q),set(range(170)))
    eq(set(p),set(a.FOLDS[(shift+17)%34][1]))
    for group in [p,q]:eq(sum(i%2 for i in group),40)
rng=Random(51004)
for t in range(74):
    v=[rng.randrange(16000) for _ in range(170)]
    u=[rng.randrange(10,11000) for _ in range(170)]
    grid=endpoints(v,u)
    times=a.endpoints(grid)
    eq(times[0],[2*x+7 for x in v])
    eq(times[1],[2*x+7 for x in u])
    eq(times[2],[2*(p+q)+14 for p,q in zip(v,u)])
    d=rng.randrange(1,170)
    eq(a.hold(rot(v,d),rot(u,d)),a.hold(v,u))
    eq(a.hold([t+78 for t in v],[t+75 for t in u]),a.hold(v,u))
    for k in [1,2,53,85]:
        x,y,plus,minus=a.edges(v,k)
        eq(x+y,sum(abs(v[i]-v[(i-k)%170]) for i in range(170)))
        eq(a.edges(rot(v,d),k),([y,x] if d%2 else [x,y])+[plus,minus])
        eq(a.edges(list(reversed(v)),k)[2:],[minus,plus])
    for k in a.ODD:
        old=a.pool(grid,37,k);new=a.pool(rot(grid,d),37,k)
        eq(new,old[::-1] if d%2 else old)
        eq(a.pool([[[x+13,y+13] for x,y in g] for g in grid],37,k),old)
        for q in [0,1]:
            eq({j for i in range(q,170,2) for j in [i,(i+k)%170]},set(range(170)))
    h=[sorted(rng.sample(range(200),13)) for _ in range(8)]
    for j in range(8):
        L=rng.randrange(100)
        for R in (L,L+15,L+72):
            eq(a.hit(h,j,L,R,9),naive(h,j,L,R,9))
# Make the two alternating matchings have opposite direction.
v=[k//2 for k in range(170)]
eq(a.best(v,1),0)
eq(a.best(rot(v,1),1),1)
eq(set(x[2] for x in a.hold(v,v)),{1})
eq(set(x[2] for x in a.hold(v,rot(v,1))),{-1})
print('PASS',n,'pair and ordering checks')
