"""Compare against explicit tick sets, including jumps back, jumps forward and equal stamps."""
from pathlib import Path
import sys,random,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from model133 import StepMap,need,counts,scan,shortest
from validate133 import check
def reject(f,*args):
    try:f(*args)
    except ValueError:return 1
    raise AssertionError('accepted fault')
def clocks():
    trials=0
    for a in range(1,10):
        for b in range(1,10):
            for z in range(b,10):
                c=StepMap([[a,b],[z,6]],10)
                ticks=list(range(a+1))+list(range(b,z+1))+list(range(6,11))
                elapsed=[*range(a+1),*range(a,a+z-b+1),*range(a+z-b,a+z-b+5)]
                need(len(ticks)==len(elapsed) and c.end==elapsed[-1],'timeline')
                for u in range(11):
                    for m in (0,1,3):
                        q=[t for t,x in zip(elapsed,ticks) if abs(x-u)<=m]
                        if q:need(c.bounds(u,m)==(min(q),max(q)),'inverse')
                        else:reject(c.bounds,u,m)
                        trials+=1
    return trials
def windows():
    r=random.Random(133);n=0
    for _ in range(1300):
        end=r.randrange(5,27)
        width=r.randrange(2,end+1)
        # Some possible sets consist only of two extremes, with no intermediate times.
        events=[]
        for j in range(r.randrange(1,13)):
            a=r.randrange(end+1)
            b=r.randrange(a,min(a+width,end+1))
            events.append([a,b])
        k=r.randrange(1,len(events)+1)
        def at(t,w):
            x=[[t-w<v<=t for v in e] for e in events]
            return sum(map(all,x)),sum(map(any,x))
        actual=scan(events,width,end,width)
        exact=[at(t,width) for t in range(width,end+1)]
        for q,key in enumerate(('guaranteed','possible')):
            h=[a[q] for a in exact]
            need(actual[key]==[max(h),h.count(max(h))],'maximum and occupancy')
        for i,t in enumerate(range(width,end+1)):
            need(counts(events,t-width,t)==list(exact[i]),'pointwise')
        # The shortest-width routine allows the enclosing interval for each stamp.
        best=next(w for w in range(1,end+2)
                  if any(sum(a<=t and b>t-w for a,b in events)>=k for t in range(end+1)))
        need(best==shortest(events,k),'least width')
        n+=len(exact)
    return n
def mutations():
    raw=Path(__file__).with_name('elapsed133.json').read_bytes()
    n=0
    for i in range(3):
        for k in ('confirmed','accepted','all_replies'):
            for field in ('fewest_ticks','max_width','ambiguous'):
                d=json.loads(raw)
                d['histories'][k]['margins'][i][field]=-1
                n+=reject(check,d)
            d=json.loads(raw)
            d['histories'][k]['margins'][i]['peak']['possible'][0]=3837
            n+=reject(check,d)
    for k in json.loads(raw)['axes']:
        d=json.loads(raw)
        d['axes'][k]['right_shift']+=1
        n+=reject(check,d)
    return n
if __name__=='__main__':print('Clock checks',clocks(),'window endpoints',windows(),'faults',mutations())
