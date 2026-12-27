"""Boundary and differential tests of the tail and progress calculations."""
from pathlib import Path
from fractions import Fraction
from random import Random
from statistics import quantiles
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import tails as c
checks=0
def eq(x,y):
    global checks
    if x!=y:raise AssertionError((x,y))
    checks+=1
def bad(f,*args):
    try:f(*args)
    except ValueError:eq(True,True);return
    raise AssertionError('not rejected')
eq(c.stats([800000]),[800000,16000000,0,800000])
eq(c.stats([800000,800001]),[1600001,16000019,1,800001])
eq(c.p95([0,10]),190)
eq(c.compare([1,2],[1,2]),[0,0,0,0])
eq(c.compare([0,0],[0,800001]),[1,1,1,1])
eq(c.med([6,5,2,4]),9)
bad(c.med,[1]*5)
bad(c.describe,[[0,0]]*8)
bad(c.stats,[-1,5,3])
bad(c.projections,0,[])
g=[[i for i in range(129)] for _ in range(4)]+[[2*i for i in range(129)] for _ in range(4)]
x=c.crossing(g)
eq(x,([64]*4,[64]*4,252*128,260*128,256,128))
# At the early boundary, include a completed segment on an exact tie.
h=[v[:] for v in g]
h[0][-1]=129;h[4][64]=129
eq(c.crossing(h)[:2],([63,64,64,64],[64]*4))
bad(c.crossing,g[4:]+g[:4])
bad(c.crossing,g[:4]+g[:4])
q=[x]*170
scale=170*256
u=c.projections(scale,q)
eq(u['reference'],170*10**6)
eq(u['lower'],[255*10**6,255*10**6])
bad(c.projections,scale,q[:-1])
rng=Random(520118)
for j in range(2,205):
    y=[rng.randrange(0,3*10**6) for i in range(j)]
    expected=quantiles([Fraction(x,2) for x in y],n=20,method='inclusive')[18]*40
    eq(c.p95(y),expected)
    eq(c.p95(list(reversed(y))),expected)
    eq(c.stats(y)[2],len([x for x in y if x>800000]))
for k in range(136):
    s=[rng.randint(0,17) for _ in range(8)]
    v=[rng.randint(20,50) for _ in range(4)]+[rng.randint(68,123) for _ in range(4)]
    g=[[a+q*j for j in range(129)] for a,q in zip(s,v)]
    a,b,p,d,full,end=c.crossing(g)
    first=min(t[-1] for t in g[:4]);last=max(t[-1] for t in g[:4])
    eq(a,[(first-t[0])//q for t,q in zip(g[4:],v[4:])])
    eq(b,[(last-t[0])//q for t,q in zip(g[4:],v[4:])])
    shifted=[[y+2761 for y in w] for w in g]
    eq(c.crossing(g),c.crossing(shifted))
    eq(c.describe(g)[1],c.describe(shifted)[1])
    eq(c.describe(g)[1],c.describe(g[:4][::-1]+g[4:][::-1])[1])
    u=c.projections(2048*128*1360*8192,[c.crossing(g)]*170)
    for j in [0,1]:eq(u['lower'][j]<=u['upper'][j],True)
    for label in ('lower','upper'):eq(0<=u[label][0]-u[label][1]<170,True)
print('PASS',checks,'tail, rank and progress checks')
