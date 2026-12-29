"""Small integer cases with exhaustive, independent enumeration and intentionally bad inputs."""
from pathlib import Path
from itertools import combinations_with_replacement,product
from random import Random
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import solve81 as s
from solve81 import Row,need
def deny(f):
    try:f()
    except ValueError:return 1
    raise AssertionError('bad input accepted')
def all_paths(row,end):
    for x in combinations_with_replacement(range(end+1),6):
        if x[0]<row.upload or x[4]<row.download or x[-1]>row.done:continue
        t=[b-a for a,b in zip(x,x[1:])]+[x[-1]-x[0]]
        if all(l<=v<=h for l,v,h in zip(row.lo,t,row.hi,strict=True)):yield x
def control(rows,end):
    choices=[list(all_paths(a,end)) for a in rows]
    feasible=0;low=end+1;high=-1
    for variant in product(*choices):
        if any(x[i]>y[i-1] for x,y in zip(variant,variant[1:]) for i in (1,3,5)):continue
        v=end-sum(y[3]-y[2] for y in variant)
        low=min(low,v);high=max(high,v);feasible+=1
    if not feasible:
        deny(lambda:s.solve(rows,0,end))
        return None,feasible
    try:cert=s.solve(rows,0,end)[0]
    except ValueError as e:
        # Matching schedules might not exist for the proposed analytic relaxations.
        # The general solver must fail closed on these cases.
        if str(e) not in ('unmatched bounds','host','stream reversal','positive cycle','event'):raise
        return False,feasible
    need([low,high]==[cert['minimum']['outside_ps'],cert['maximum']['outside_ps']],'exact range')
    return cert,feasible
def examples():
    rng=Random(4581)
    for i in range(135):
        rows=[]
        for j in range(1+i%2):
            l=[rng.randrange(2),0,1,0,rng.randrange(2),rng.randrange(0,4)]
            h=[rng.randrange(l[0],3),rng.randrange(2),rng.randrange(1,4),rng.randrange(2),
               rng.randrange(l[4],3),rng.randrange(2,7)]
            rows.append(Row(rng.randrange(0,2+j),rng.randrange(0,4),rng.randrange(3+j,7),l,h))
        yield rows,6
def main():
    passes=[];counts=[0]*3;tested=0
    for rows,end in examples():
        result,n=control(rows,end)
        counts[0 if result is None else 1 if result is False else 2]+=1;tested+=n
        if result:passes.append([rows,0,end,result])
    base=Row(0,0,15,[1,0,3,0,1,5],[1,0,3,0,1,5])
    trials=0
    trials+=deny(lambda:s.solve([base,base._replace(done=7)],0,15))
    trials+=deny(lambda:s.solve([base._replace(download=15)],0,15))
    trials+=deny(lambda:s.solve([base._replace(hi=[1,0,3,0,1,4])],0,15))
    trials+=deny(lambda:s.solve([base._replace(upload=12)],0,15))
    trials+=deny(lambda:s.audit([[0,1,1,4,4,5]]*2,[base,base],0,15))
    trials+=deny(lambda:s.audit([[0,1,1,3,4,5]],[base],0,15))
    trials+=deny(lambda:s.limits([1]*6,1001,0))
    trials+=deny(lambda:s.limits([1]*5,0,0))
    trials+=deny(lambda:s.limits([1]*5+[True],1,0))
    # A single terminal deadline can exclude the loose cap from the feasible set.
    q=base._replace(hi=[1,0,10,0,1,7])
    need(s.width(q)==(3,5),'whole span')
    need(s.solve([q],0,15)[0]['minimum']['outside_ps']==10,'span control')
    x=base._replace(hi=[1,0,10,0,1,12],done=7)
    need(s.solve([x],0,15)[0]['minimum']['outside_ps']==10,'deadline control')
    need(counts==[22,0,113] and tested==2395 and trials==9,'coverage')
    if sys.argv[1:]==['--pipe']:
        print(json.dumps(passes,separators=(',',':')))
    else:print('Impossible, unmatched, certified',counts,'exhaustive assignments',tested,'rejections',trials)
if __name__=='__main__':main()
