"""Small independent integer schedules and controls for the R74 interval solver."""
from itertools import product
from random import Random
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import return_gap as study
from return_gap import need,graph,advance,back,pair,encode
def elements(row):
    bottom,top,first,delay,stop=row
    for dt in product(*(range(a,b+1)for a,b in zip(bottom[:5],top[:5]))):
        length=sum(dt)
        if not bottom[5]<=length<=top[5]:continue
        for x in range(first,stop-length+1):
            p=[x]
            for v in dt:p.append(p[-1]+v)
            if p[4]>=delay:yield p
def leg(x,y):
    return all(x[i]<=y[i-1] for i in (1,3,5))
def oracle(q):
    a,b,c=[list(elements(row))for row in q]
    histories=[]
    for x in a:
        for y in b:
            if not leg(x,y):continue
            for z in c:
                if leg(y,z):histories.append((x,y,z))
    if not histories:return None
    out=[]
    for i in (0,1):
        gaps=[];both=[]
        for sample in histories:
            u,v=sample[i:i+2]
            gaps.append(v[2]-u[3])
            both.append(max(0,min(v[3],u[5])-max(v[2],u[4])))
        out.append([[min(t),max(t)]for t in [gaps,both]])
    return dict(count=len(histories),ranges=out,
        early=[[min(x[k][j]for x in histories)for j in range(6)]for k in range(3)],
        late=[[max(x[k][j]for x in histories)for j in range(6)]for k in range(3)])
def close(q):
    try:d=[graph(r[0],r[1])for r in q]
    except ValueError:return None
    e=[];l=[];prev=[0]*3
    for g,(_,_,start,after,end) in zip(d,q):
        x=advance(g,start,after,prev)
        if x[5]>end:return None
        e.append(list(x));prev=x[1::2]
    nxt=[999]*3
    for g,v in zip(d[::-1],q[::-1]):
        x=back(g,v[-1],nxt)
        l.insert(0,list(x));nxt=x[::2]
    bounds=[]
    for i in (0,1):
        y=pair(d[i],d[i+1],e[i],l[i],e[i+1],l[i+1])
        bounds.append([list(v)for v in y])
    return dict(early=e,late=l,ranges=bounds)
def cases():
    rng=Random(74)
    for case in range(4096):
        q=[]
        for i in range(3):
            a=[rng.randrange(2),rng.randrange(2),rng.randint(1,3),rng.randrange(2),rng.randint(1,2)]
            b=a.copy()
            for j in rng.sample(range(5),rng.randint(1,2)):b[j]+=1
            base=sum(a)
            whole=base+rng.randrange(2)
            top=whole+rng.randrange(3)
            if (case+3*i)%31==0:whole=top=sum(b)+1
            first=i*2+rng.randrange(2)
            q.append([a+[whole],b+[top],first,first+base-2+rng.randrange(4),first+base+rng.randrange(5)+case%2])
        yield q
def proof():
    tests=[];count=no=0
    for q in cases():
        ans=oracle(q)
        if ans is None:no+=1
        else:count+=ans.pop('count')
        need(ans==close(q),'direct enumeration')
        tests.append([q,ans])
    need(0<no<len(tests) and count>10000,'positive and negative examples')
    return tests,[len(tests)-no,no,count]
if __name__=='__main__':
    items,summary=proof()
    if sys.argv[1:]==['--pipe']:print(encode([items,summary]).decode())
    else:print('Feasible cases, impossible cases, simultaneous assignments',summary)
