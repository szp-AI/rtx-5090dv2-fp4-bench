"""Exhaustive checks on small artificial tables and the conditional test."""
from pathlib import Path
from collections import defaultdict
from itertools import permutations,product
import json,random,math,sys,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import compare109 as a
from compare109 import need,HERE
def direct(x,y,mask):
    def groups(table):
        g=defaultdict(list)
        for r in table:
            projection=tuple(r[i] for i in range(4) if (mask>>i)&1)
            g[projection].append(r[-1])
        return g
    u,v=map(groups,(x,y));out={0};count=trials=0
    for h in u.keys()&v.keys():
        left,right=u[h],v[h];k=min(len(left),len(right))
        count+=k
        values=set()
        if len(left)>=len(right):
            for p in permutations(left,k):
                values.add(sum(b-a for a,b in zip(p,right,strict=True)));trials+=1
        else:
            for p in permutations(right,k):
                values.add(sum(b-a for a,b in zip(left,p,strict=True)));trials+=1
        out={x+y for x in out for y in values}
    return count,min(out),max(out),trials
def examples():
    rng=random.Random(1109);tested=0;assignments=0
    for i in range(128):
        def table():
            return [[0,0,0,0,rng.randint(1000,4000)]]+[[rng.randrange(2) for _ in range(4)]+[rng.randrange(2300,2900)]
                for _ in range(rng.randint(0,5))]
        x=table();y=table()
        for mask in range(16):
            n,lo,hi,trials=direct(x,y,mask)
            got=a.bounds(x,y,mask)
            need(got['pairs']==n and got['delta_dTH_sum']==[lo,hi],'matching')
            need(got['delta_micro_THS']==[a.bracket(100000*lo,n)[0],a.bracket(100000*hi,n)[1]],'bounds')
            reverse=a.bounds(y,x,mask)
            need(reverse['pairs']==n and reverse['delta_dTH_sum']==[-hi,-lo],'reverse')
            tested+=1;assignments+=trials
    return tested,assignments
def tails():
    nchecks=0
    for n in range(1,18):
        for k in range(1,n+1):
            for u,v in product(range(7),repeat=2):
                if not u+v:continue
                num=sum(math.comb(n,j)*u**j*v**(n-j) for j in range(k,n+1))
                need(a.threshold(n,k,u,v)==(40*num>=(u+v)**n),'binomial tail')
                nchecks+=1
    return nchecks
def edits():
    old=json.loads((HERE/'counts109.json').read_bytes())
    trials=0
    def broken(*path):
        nonlocal trials
        doc=copy.deepcopy(old);node=doc
        for key in path[:-2]:node=node[key]
        node[path[-2]]=path[-1]
        try:a.compute(doc)
        except (TypeError,ValueError,KeyError,IndexError):trials+=1
        else:raise RuntimeError('accepted change')
    broken('pool_reconciled',True);broken('observed_only',1);broken('memory_MHz',14001)
    broken('versions',list(reversed(old['versions'])));broken('baseline','new')
    for i in range(2):
        broken('arms',i,'seconds',1)
        for j in range(2):
            broken('arms',i,'events',j,0,False)
            path=['arms',i,'histograms',j,0]
            for k,v in enumerate([-1,0.3,'1',False,0,0]):broken(*path,k,v)
            broken(*path[:-1],0,old['arms'][i]['histograms'][j][1])
    return trials
if __name__=='__main__':
    need(not sys.argv[1:],'no arguments')
    print('Artificial tables and arrangements',examples(),'tail sums',tails(),'negative tests',edits())
