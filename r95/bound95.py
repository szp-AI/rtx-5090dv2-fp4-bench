"""Exhaustive lower bounds on incidences, with no rectangularity assumption."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from layout95 import HERE,need,enc,sha,document
from itertools import product
from functools import cache

def configs(a,b,d,goal,limit):
    cost=[0]+[min(a*i+b*j+d for i in range(1,9) for j in range(1,9) if i*j>=n) for n in range(1,25)]
    # Relax each piece to its bounding box. Sort the eight triples so each
    # multiset occurs once. Sorting marginal areas loses coupling only AFTER
    # the complete joint triples reach the correct three panel sizes.
    allw=[(sum(cost[k] for k in r),r) for i in range(25) for j in range(25-i) for r in [(i,j,24-i-j)]]
    allw=sorted(x for x in allw if x[0]<=limit)
    # Each marginal can relax the sum across warps independently.
    @cache
    def lower(n,q):
        if not n:return 0 if q==0 else 10**4
        return min(cost[k]+lower(n-1,q-k) for k in range(min(24,q)+1))
    def walk(left,depth,amount,at,terms):
        if not depth:
            if left==(0,0,0):yield tuple(sorted(tuple(sorted([v for v in row if v],reverse=True)) for row in zip(*terms)))
            return
        if amount+sum(lower(depth,k) for k in left)>=goal:return
        for idx in range(at,len(allw)):
            val,w=allw[idx]
            if amount+val*depth>=goal:break
            x,y,z=left[0]-w[0],left[1]-w[1],left[2]-w[2]
            if x<0 or y<0 or z<0:continue
            yield from walk((x,y,z),depth-1,amount+val,idx,terms+[w])
    return cost,set(walk((64,64,64),8,0,0,[]))
def tighten(a,b,d,goal,limit=10**4):
    cost,qs=configs(a,b,d,goal,limit)
    shapes={n:sorted((a*r+b*c+d,r,c,r*c-n) for r in range(1,min(n,8)+1) for c in range(1,min(n,8)+1) if r*c>=n) for n in range(1,25)}
    for n in shapes:
        spare=min(cost[t]+cost[24-n-t] for t in range(25-n))
        shapes[n]=[v for v in shapes[n] if v[0]+spare<=limit]
    @cache
    def cheap(x):return sum(cost[k] for k in x)
    # The occupied row supports must have enough columns on each of the
    # eight rows. Test the transposed statement independently as well.
    @cache
    def lines(counts,sizes,n=8):
        if n==0:return not any(counts)
        if any(j>n for j in counts) or sum(i*j for i,j in zip(counts,sizes))<n*8:return False
        for row in product(*([ (1,) if x==n else (0,1) if x else (0,) for x in counts])):
            if sum(i*j for i,j in zip(row,sizes))<8:continue
            if lines(tuple(x-y for x,y in zip(counts,row)),sizes,n-1):return True
        return False
    @cache
    def refine(s,cap):
        best=cap;route=[]
        def f(picks,amount):
            nonlocal best,route
            if len(picks)==len(s):
                if sum(v[1] for v in picks)+sum(n//8 for v,n in zip(picks,s) if v[2]==8)<16:return
                if sum(v[2] for v in picks)+sum(n//8 for v,n in zip(picks,s) if v[1]==8)<16:return
                r=tuple(v[1] for v in picks);c=tuple(v[2] for v in picks)
                # Shared rows and columns force intersection of bounding
                # boxes. If no other piece covers a row and neither of two
                # pieces spans eight columns, both must touch that row.
                for i,(_,x,y,t) in enumerate(picks):
                    for _,u,v,w in picks[:i]:
                        rr=max(0,x+u-8,8-sum(r)+x+u if max(y,v)<8 else 0)
                        cc=max(0,y+v-8,8-sum(c)+y+v if max(x,u)<8 else 0)
                        if rr*cc>t+w:return
                if not lines(r,c) or not lines(c,r):return
                best=amount;route=picks
                return
            i=len(picks);lo=cheap(s[i+1:])
            for v in shapes[s[i]]:
                val,r,c,e=v
                if amount+val+lo>=best:break
                if any(max(r+k-8,0)*max(c+l-8,0)>e+z for _,k,l,z in picks):continue
                f(picks+[v],amount+val)
        f([],0)
        return best,route
    unsolved=[]
    for triple in sorted(qs,key=lambda p:sum(cheap(x) for x in p)):
        w=goal-sum(cheap(x) for x in triple)
        profile=[]
        for x in triple:
            if w<=0:break
            m,r=refine(x,cheap(x)+w)
            w+=cheap(x)-m;profile.append(r)
        if w>0:unsolved.append((goal-w,triple,profile))
    need(not unsolved,'lower bound not certified')
    return dict(marginals=len(qs),marginals_sha256=sha(enc(sorted(qs))),survivors=len(unsolved))

SCENARIOS=[(5,4,1,480,59),(5,4,1,436,60),(5,4,1,430,63),(5,4,1,422,68),(5,4,1,420,255),(1,1,0,92,255)]
def proof():
    diagram=document()
    out=[]
    for a,b,d,goal,limit in SCENARIOS:
        item=tighten(a,b,d,goal,limit)
        out.append(dict(weights=[a,b,d],strictly_below=goal,at_most=limit,**item))
    need([v['marginals'] for v in out]==[0,3,6,37,35,11],'counts')
    need(8*59<480 and 5*8+4*8+3<=255 and 3*(5*8+4*8+1)<255,'caps')
    # One vector costs 128 distinct words over a warp and four per lane.
    # Metadata counts are the same in the two models. The difference is exactly 124 times the vector total.
    need(124*92+420==diagram['arms']['a69']['total'][5],'unique minimum')
    return dict(layout=diagram,certificate=out,optima=[[60,436],[61,430],[64,422],[69,420]],
                minimum_vectors=92,minimum_distinct_words=11828)
def main():
    result=proof();data=enc(result)+b'\n'
    dest=HERE/'proof95.json'
    if sys.argv[1:]==['--write']:
        with dest.open('xb') as f:f.write(data)
    else:need(sys.argv[1:]==[],'options')
    need(data==dest.read_bytes(),'replay')
    print('Minimum words',result['minimum_distinct_words'],'optima',result['optima'],'projection checks',[v['marginals'] for v in result['certificate']])
if __name__=='__main__':main()
