"""Exhaustive small schedules and direct independent clipping tests, no GPU work."""
from pathlib import Path
from itertools import combinations,combinations_with_replacement
import random,sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import interval111 as x
from interval111 import need
def count(test,t):
    return sum(a<=t<b for a,b in test)
def brute(v,cap):
    span=range(1+max(e for s,e in v))
    occ=[count(v,t) for t in span]
    t=max([min(e for s,e in q)-max(s for s,e in q) for q in combinations(v,cap+1)]+[0])
    i=next((k for k,z in enumerate(occ) if z>cap),None)
    return [max(occ),t,sum(max(z-cap,0) for z in occ),i]
def flexible(blocks,k):
    p=[(min(a for a,b in q),max(b for a,b in q),[b for a,b in q]) for q in blocks]
    warp=len(blocks[0]);c=warp*k;span=range(1+max(b for a,b,_ in p))
    allp=[(a,b) for a,b,_ in p]
    def occupancy(kind,m):
        v=[(a,min(e+m,b) if kind=='delay' else max(e,b-m)) for a,b,v in p for e in v]
        return [count(v,t) for t in span]
    immediate=occupancy('delay',0)
    over=[max(0,count(allp,t)*warp-c) for t in span]
    trials=[a for a in set(s for s,e in allp) if over[a]]
    fail=sum(immediate[i]>c for i in trials)
    late=early=None
    if not fail:
        if trials:late=max(i for i in span if max(occupancy('delay',i))<=c)
        early=min(i for i in span if max(occupancy('lead',i))<=c)
    return [max(immediate),max(over),len(trials),fail,late,early]
def generate():
    metrics=[];release=[]
    for n in range(1,5):
        for v in combinations_with_replacement(list(combinations(range(5),2)),n):
            for k in range(1,4):
                want=brute(v,k)
                need(want==x.windows(v,k),'tuple')
                metrics.append((v,k,want))
    seed=random.Random(111)
    for i in range(1024):
        w=seed.choice([1,2,4]);k=seed.randint(1,4)
        blocks=[]
        for _ in range(seed.randint(1,7)):
            pivot=seed.randint(0,9)
            r=[(seed.randint(0,pivot),seed.randint(pivot+1,11)) for j in range(w)]
            blocks.append(r)
        want=flexible(blocks,k)
        other=x.describe(blocks,k)
        need(other[1]==want,'release')
        release.append([blocks,k,other])
    return dict(intervals=metrics,blocks=release)
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--pipe']),'mode')
    v=generate()
    if sys.argv[1:]:print(json.dumps(v,separators=(',',':')))
    else:
        print('Enumerated intervals and block schedules',len(v['intervals']),len(v['blocks']))
        need(x.windows([(0,3),(3,4)],1)==[1,0,0,None],'tie')
        for w in (1,2,4):
            z=[[(0,3)]*w,[(0,4)]*w]
            need(x.describe(z,1)[1][3]==1,'overlap without early completion')
