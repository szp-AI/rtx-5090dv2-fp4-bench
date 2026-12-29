"""Offline synthetic tests against direct enumeration and one-release-at-a-time simulation."""
from pathlib import Path
from itertools import product
from random import Random
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bounds as b
from q0proof import require
def direct(pairs):
    best=0;counts=[0,0,0]
    for j,(start,_) in enumerate(pairs):
        for i,(_,end) in enumerate(pairs[:j+1]):
            gap=start-end;count=j-i+1
            if gap*b.GOAL<=count*b.UNIT:best=max(best,count)
            for k,t in enumerate((0,40*b.MS,200*b.MS)):
                if gap<=t:counts[k]=max(counts[k],count)
    return best,counts
def tests():
    n=0
    for m in range(1,8):
        for sequence in product([0,b.UNIT//b.GOAL,b.UNIT//b.GOAL+1,33*b.MS],repeat=m):
            prefix,out=b.total_time(sequence)
            expected,counts=direct(list(zip(prefix,prefix[1:])))
            require(out==b.bound(expected),'all interior service durations')
            require(counts==[b.services(prefix,x*b.MS) for x in [0,40,200]],'fixed interior time')
            n+=1
    require(n==21844,'cases')
    rng=Random(6644)
    for _ in range(3000):
        r=[];d=[];t=0
        for j in range(rng.randint(1,33)):
            t+=rng.randrange(0,80)*b.MS
            r.append(t)
            d.append(max(d[-1] if d else 0,t+rng.randint(0,120)*b.MS))
        best,counts=direct(list(zip(r,d)))
        require(b.touch(r,d)==b.bound(best),'all host durations')
        require(counts==[b.max_jobs(r,d,x*b.MS) for x in [0,40,200]],'fixed host duration')
    data=[[31*i,92,94,30_000_000] for i in [0]+[1]*31]
    r=b.report(data,1060*10**6,'pilot')
    require(r['service_bound']==b.bound(6) and not r['hits_rate'],'sample rate')
    def reject(fn):
        try:fn()
        except (TypeError,KeyError,ValueError):return
        raise ValueError('bad fixture accepted')
    for i in (0,1,2,7,18,31):
        for k in range(4):
            old=data[i][k];data[i][k]=False
            reject(lambda:b.report(data,1060*10**6,'pilot'))
            data[i][k]=old
    reject(lambda:b.report(data,1060*10**6,'duration'))
    reject(lambda:b.report(data,600*10**6,'pilot'))
    reject(lambda:b.report(data[:-1],1060*10**6,'pilot'))
    reject(lambda:b.report([[30,90,90,45*10**6]]*32,1060*10**6,'pilot'))
    reject(lambda:b.report([[31,94,260,30*10**6]]*32,1400*10**6,'pilot'))
    reject(lambda:b.report([[31,98,99,30*10**6]]*32,1400*10**6,'pilot'))
    print('Synthetic only.',n,'services, 3000 independent host series, 30 rejected records.')
if __name__=='__main__':tests()
