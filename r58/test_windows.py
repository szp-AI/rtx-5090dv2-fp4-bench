"""Small exhaustive comparisons under real-valued windows and integer marker times."""
from pathlib import Path
from random import Random
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import windows as w,coarse as c
def brute(items,u,g,pad,widths):
    items=[(a-pad,b+pad) for a,b in items]
    starts=set(l for l,_ in items);ends=set(r for _,r in items)
    # Enumerate windows at each transition for both endpoint conventions.
    def count(span):
        full=max(sum(a>=x and b*g<=x*g+span for a,b in items) for x in starts)
        touch=max(sum(a*g<x*g+span and b>=x for a,b in items) for x in ends)
        return full,touch
    pairs=[count(j*u) for j in range(1,len(items)+1)]
    return [[max([0]+[j for j,y in enumerate(pairs,1) if y[h]>=j]) for h in (0,1)],
            [count(d*g) for d in widths]]
def check():
    r=Random(81058)
    fixed=[[(0,1)],[(0,1),(1,2)],[(0,1),(1,2),(0,4)],[(0,1)]*5,[(0,20),(5,6),(5,12),(4,12)]]
    n=0
    for trial in range(440):
        items=[]
        for _ in range(1+trial%11):
            a=r.randrange(18)
            items.append((a,a+1+r.randrange(15)))
        if trial<len(fixed):items=fixed[trial]
        for u,g in [(1,1),(7,3),(2,7),(3,1),(987,349)]:
            for pad in (0,1,2):
                widths=(1,2,6,15,27)
                z=w.profile(items,u,g,pad,widths)
                a,b=brute(items,u,g,pad,widths)
                w.need([z['lower_segments'],z['upper_segments']]==a and
                       list(zip(z['contained'],z['touched']))==b,'small example')
                n+=1
    reject=0
    cases=[(w.profile,([],3)),(w.profile,([(1,1)],3)),(w.profile,([(-1,1)],1)),
           (w.profile,([(0,1)],0)),(w.profile,([(0,1)],1,0)),(w.profile,([(0,1)],1,1,-1)),
           (w.profile,([(0,1)],1,1,0,[1,0])),(w.profile,([(True,4)],4)),
           (c.assign,([(0,1)],[(1,5,c.segment)])),(c.assign,([(2,4)],[(0,2,c.segment)])),
           (c.assign,([(0,1)],[(0,2,c.segment-1)])),(c.assign,([(0,1)],[(0,2,c.segment+1)])),
           (c.check,([(0,1)],[(0,2,c.segment)],[(0,0,0)])),
           (c.check,([(0,1)],[(0,2,c.segment)],[(0,0,c.segment-1)])),
           (c.check,([(0,1)],[(1,2,c.segment)],[(0,0,c.segment)]))]
    for fn,args in cases:
        try:fn(*args)
        except ValueError:reject+=1
        else:raise ValueError('case not rejected')
    return n,reject
if __name__=='__main__':print('Small instances and invalid cases',check())
