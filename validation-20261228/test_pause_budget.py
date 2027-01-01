"""Compare both allocators with exhaustive matchings on small arbitrary workloads."""
from pathlib import Path
from itertools import combinations_with_replacement
from random import Random
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pause_budget import allocate,limits

def brute(size,fixed,delays):
    used=sum(1<<t for t in range(size) if any(l<=t<r for l,r in fixed))
    slots={used}
    for l,r,units in delays:
        cells=[1<<i for i in range(size)if l<=i<r]
        for _ in range(units):
            slots.update(x|m for x in tuple(slots)for m in cells)
    return [used.bit_count(),max(x.bit_count()for x in slots)-used.bit_count()]

def supply():
    groups=[(a,b,c)for a in range(3)for b in range(a+1,4)for c in (1,2)]
    for items in combinations_with_replacement(groups,3):
        for mask in range(8):
            yield 3,[(j,j+1)for j in range(3)if mask&(1<<j)],items
    rng=Random(27183)
    for _ in range(1500):
        size=rng.randint(1,7)
        def interval():return sorted(rng.randint(-2,size+2)for _ in (0,1))
        yield size,[interval()for _ in range(rng.randrange(6))],[(*interval(),rng.randrange(5))for _ in range(rng.randrange(6))]

def jobs():
    rng=Random(27184)
    for i in range(1200):
        s=rng.randint(2,15)
        js=sorted(rng.randint(1,s)for _ in range(i%7))
        ok=[(rng.randint(1,s),rng.choice([0,1,500,999,1000,1400,3001,5999]))for _ in range(i%11)]
        e=i%4
        got=limits(js,ok,e,s)
        expected=[]
        for a,b in zip([0,*js],[*js,s]):
            if a==b:continue
            cut=b*1000
            for t,delay in ok:
                if 1000*(t-a-1-e)>=delay:cut=min(cut,(t+1+e)*1000-delay)
            expected.append((1000*a,cut))
        if got!=expected:raise ValueError('censor')
        yield [js,ok,e,s,got]

def verify():
    out=[]
    for size,fixed,loads in supply():
        b=brute(size,fixed,loads)
        if allocate(size,fixed,loads)!=b:raise ValueError('matchings')
        out.append((size,fixed,loads,b))
    more=list(jobs())
    for f in [lambda:allocate(0,[],[]),lambda:allocate(5,[(4,3)],[]),
              lambda:allocate(5,[],[(0,1,-1)]),lambda:limits([2,1],[],0),lambda:limits([],[(1,-3)],0)]:
        try:f()
        except ValueError:continue
        raise ValueError('guard')
    if sys.argv[1:]==['--fixtures']:print(json.dumps([out,more],separators=(',',':')))
    else:print(len(out),'matchings,',len(more),'censor cases and 5 guards')
if __name__=='__main__':verify()
