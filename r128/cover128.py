"""Finite witnesses for single-tap impossibility and a lower bound for extra reads."""
from itertools import combinations
def require(s,reason):
    if not s:raise ValueError(reason)
def phi(j):
    return (j//2+15*(j%2))%30
def windows():
    return [[(i+u*step)%60 for u in range(6)] for step in (1,2) for i in range(60)]
def single():
    # Within a 60-use slot period each label in the first 30 must reappear once
    # at +/-1 from its first position plus 30. The remaining assignment is forced.
    mates={i:{x for x in (i+29,i+31) if 30<=x<60} for i in range(30)}
    assignment={}
    while mates:
        left,k=next((i,v) for i,v in mates.items() if len(v)==1)
        right=next(iter(k));assignment[left]=right;del mates[left]
        for v in mates.values():v.discard(right)
    require(all(assignment[i]==30+(i^1) and phi(i)==phi(assignment[i]) for i in range(30)),'pairing')
    masks=[]
    for window in windows():
        masks.append(sum(1<<phi(j) for j in window))
    require(all(x.bit_count()==6 for x in masks),'six distinct')
    # Any six spatially consecutive offsets correspond to a six-element subset.
    # The family of required hits is closed under adding one modulo 30.
    require(all((((x<<1)&((1<<30)-1))|(x>>29)) in masks for x in masks),'normalization')
    tried=slot=both=0
    for group in combinations(range(1,30),5):
        mask=1+sum(1<<k for k in group)
        tried+=1
        if not all(mask&m for m in masks[:60]):continue
        slot+=1
        if all(mask&m for m in masks[60:]):both+=1
    require((tried,slot,both)==(118755,146,0),'fixed-slot obstruction')
    return dict(tried=tried,slot=slot,both=both)
def missing():
    # Start of a 6-position spatial interval, start of six repeated appearances, stride.
    base=[(11*phi(i))%30 for i in range(60)]
    missed=[];counts=[]
    for step in (1,2):
        n=0
        for i in range(60):
            times=[(i+step*j)%60 for j in range(6)]
            for a in range(30):
                if all((base[j]-a)%30>=6 for j in times):
                    missed.append((a,times))
                    n+=1
        counts.append(n)
    loads=[[0]*30 for _ in range(60)]
    for a,times in missed:
        for j in times:
            for x in range(6):loads[j][(x+a)%30]+=1
    cap=max(max(t) for t in loads)
    require(counts==[120,240] and cap==12,'cover bound')
    return dict(residual=counts,per_addition=cap,per_slot=(len(missed)+cap-1)//cap)
def options():
    # Check every phase-4 scheme with two extra offsets per period.
    import itertools
    feasible=[]
    for a,b in combinations(range(4),2):
        for x,y in itertools.product(range(1,30),repeat=2):
            extra=[0]*4;extra[a]=x;extra[b]=y
            for step,i in itertools.product((1,2),range(4)):
                hits=set()
                for n in range(i,i+6*step,step):
                    h=11*phi(n)%30
                    hits.update((h,(h+extra[n%4])%30))
                row=sorted(hits)
                if max(y-x for x,y in zip(row,row[1:]+[row[0]+30]))>6:break
            else:feasible.append(extra)
    require(len(feasible)==32,'alternating patterns')
    return feasible
def proof():return dict(single=single(),addition=missing(),phase4=sorted(options()))
if __name__=='__main__':print(single(),missing(),len(options()))
