"""Tie, cutoff, interpolation and accounting checks without a device."""
from pathlib import Path
from random import Random
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import end_effect as x
checks=0
def eq(a,b):
    global checks
    if a!=b:raise AssertionError((a,b))
    checks+=1
def bad(f,*args):
    try:f(*args)
    except ValueError:eq(True,True);return
    raise AssertionError('bad input')
eq(x.measure([]),[0,None,None,0,0,0,0])
eq(x.measure([(224,160),(225,160),(0,0)]),[3,448,320,2,1,0,0])
eq(x.measure([(10000,5000),(10001,5000)]),[2,20001,10000,2,2,2,1])
bad(x.dual,0,1)
bad(x.transition,[])
for a in [8,20,1001,34080]:
    for d in [-1,0,1,a-1,a,a+1]:
        eq(x.dual(a,d),2*min(max(0,d),a)+max(0,a-max(d,0)))
v=[list(range(129)) for _ in range(4)]+[[2*i for i in range(129)] for _ in range(4)]
eq(x.cutoff(v,128)[1][0],(2,2,64,66))
eq(x.cutoff(v,128,True)[1][0],(2,2,64,65))
eq(x.cutoff(v,127)[1][0],(2,2,63,65))
bad(x.cutoff,v[4:]+v[:4],126)
bad(x.cutoff,v[:4]*2,128)
pairs=[[(192,128),(200,10),(140,100),None,(150000,1)],
       [(160,91),(100,80),None,(132,72),(80,16)]]
for k in [1,-1]:
    p=x.compare(*(z[::k] for z in pairs))
    eq(p['all'][2],[0,1,2,0])
    eq(p['short'][2],[0,1,1,0])
# Work accounting at an exact tie. There are 128*680 front completions
# and 64*680 late completions before or at the common time.
r=dict(wall_ns=300,ops=128*1360*15,requested=2,phase='observed')
u=x.final_interval([v]*170,r)
eq(u['suffix_ns'],128)
eq(u['missing'],64*680)
eq(u['strict_missing'],63*680)
eq(u['credited_ntops'][0],(680*192*15*10**6)//172)
eq(u['credited_ntops'][1],(680*193*15*10**6)//172)
bad(x.final_interval,[v]*170,dict(r,requested=1))
bad(x.final_interval,[v]*170,dict(r,wall_ns=250))
gen=Random(53012)
for _ in range(96):
    g=[]
    for i in range(8):
        z=[gen.randrange(8)]
        for j in range(128):
            z.append(z[-1]+gen.randrange(5,15)+(7 if i>=4 else 0))
        g.append(z)
    g2=[[u+101 for u in q] for q in g]
    for k in range(120,129):
        eq(x.cutoff(g,k),x.cutoff(g2,k))
        mark=max(q[k] for q in g[:4])
        first=min(q[k] for q in g[:4])
        for j,q in enumerate(g[4:]):
            u=max(i for i in range(k+1) if q[i]<=first)
            h=min(i for i in range(k+1) if q[i]>mark)+1
            got=x.cutoff(g,k)[1][j]
            eq(got,(q[u]-q[u-1],q[h]-q[h-1],u,h) if 1<=u and h<=k else None)
print('PASS',checks,'end-window tests')
