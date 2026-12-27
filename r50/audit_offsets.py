"""Replay all 169 control group offsets and two time halves from public R46 markers. CPU only."""
from pathlib import Path
from bisect import bisect_left
from itertools import pairwise,chain,combinations
from statistics import median
from math import inf
import sys,json,hashlib
here=Path(__file__).resolve().parent
r46=here.parent/'r46'
r49=here.parent/'r49'
def need(x,why):
    if not x:raise ValueError(why)
def fingerprint(file,h):
    need(not file.is_symlink() and hashlib.sha256(file.read_bytes()).hexdigest()==h,'bytes '+file.name)
fingerprint(r46/'markers.py','a77722b639ca4bcbcf3b5fb58ba436973a3f89659f3fa9e71549450d889e4b7d')
fingerprint(r49/'audit_gaps.py','da66d8c19d7dceb8ca7e773ba52588739acd50d9f2a4f3127321e68adab3078a')
fingerprint(r46/'audit_grid.py','e77c36b3cc6faeda77cd98be2b39e733ae4d28cc254987dd40c971752130c9c9')
sys.path[:0]=[str(r46),str(r49)]
import markers as m
from audit_gaps import all_gaps
G=170
CUT=150000
def manifest():
    want={'audit_offsets.py','test_offsets.py','crosscheck.cjs','offsets.json.gz','LICENSE','README.md','.gitattributes'}
    for line in (here/'SHA256SUMS').read_text('ascii').splitlines():
        digest,name=line.split('  ')
        need(name in want,'unexpected filename')
        fingerprint(here/name,digest)
        want.remove(name)
    need(not want,'missing file')
def insert(two,lane,y):
    # Keep the two earliest endpoints belonging to distinct lanes.
    i,a,j,b=two
    if lane==i:return i,min(a,y),j,b
    if y<a:return lane,y,i,a
    if y<b:return i,a,lane,y
    return two
def build(group,med):
    segments=sorted((x,y,j) for j,v in enumerate(group) for x,y in pairwise(v))
    need(med>0 and len(group)==8 and all(len(v)>=2 for v in group),'layout')
    starts=[];table=[]
    qualified=anyspan=(-1,inf,-1,inf)
    for x,y,j in reversed(segments):
        need(y>x,'segment')
        starts.append(x)
        if 2*(y-x)<=3*med:
            qualified=insert(qualified,j,y)
        anyspan=insert(anyspan,j,y)
        table.append((qualified[0],qualified[1],qualified[3],anyspan[0],anyspan[1],anyspan[3]))
    return starts[::-1],table[::-1]+[(-1,inf,inf,-1,inf,inf)]
def query(index,skip,L,R):
    # Lower and upper ends are integer limits including ties.
    starts,table=index
    j,d,e,k,f,h=table[bisect_left(starts,L)]
    return (e if j==skip else d)<=R,(h if k==skip else f)<=R
def central(a,b):
    part=(b-a+3)//4
    return a+part,b-part
def split_at(a,b,twice_mid):
    return 0 if 2*b<=twice_mid else 1 if 2*a>=twice_mid else -1
def panel(groups,counts,h1,h2,minimum):
    valid=[i for i in range(groups) if min(counts[0][i],counts[1][i])>=minimum]
    result=[0]*4
    for i,j in combinations(valid,2):
        a=bool(h1[i][j] or h1[j][i])
        b=bool(h2[i][j] or h2[j][i])
        result[2*a+b]+=1
    need(sum(result)*2==len(valid)*(len(valid)-1),'pairs')
    return result
def same_source(groups,counts,h1,h2):
    sites=agree=flip=none=both=0
    for i in range(groups):
        if min(counts[0][i],counts[1][i])<4:continue
        sites+=1
        z=[0]*4
        for j in range(groups):
            if i!=j:z[2*bool(h1[i][j])+bool(h2[i][j])]+=1
        agree+=z[0]*z[3]
        flip+=z[1]*z[2]
        none+=z[0]*z[2]
        both+=z[1]*z[3]
    return [sites,agree,flip,none,both]
def inspect(i,run,grid,old):
    need(run['phase']=='observed' and len(grid)==G and old['run']==i and
         run['kind']==old['kind'] and run['requested']==old['blocks'],'metadata')
    med=median(y-x for g in grid for v in g for x,y in pairwise(v))
    need(med==old['median_ns'] and med==int(med),'median')
    med=int(med)
    lo,hi,gaps,_=all_gaps(list(chain.from_iterable(grid)),CUT)
    need([(q['left_ns'],q['right_ns']) for q in old['gaps']]==gaps and
         old['first_ns']==lo and old['last_ns']==hi,'shared span')
    bounds=[(max(v[0] for v in g),min(v[-1] for v in g)) for g in grid]
    raw=untouched=common=0
    zeros=lambda:[0]*G
    matrix=lambda:[zeros() for _ in range(G)]
    counts=[zeros(),zeros()]
    records=[]
    for s,g in enumerate(grid):
        start,stop=bounds[s]
        for j,v in enumerate(g):
            for x,y in pairwise(v):
                if y-x<CUT:continue
                raw+=1
                if any(x<=a and b<=y for a,b in gaps):continue
                untouched+=1
                if x<start or y>stop:continue
                L,R=central(x,y)
                full=lo<=x and y<=hi
                half=split_at(x,y,lo+hi) if full else -1
                common+=full
                if half!=-1:counts[half][s]+=1
                records.append((s,j,x,y,L,R,full,half))
    need(raw==old['before']['anchors'] and untouched==old['untouched']['anchors'],'anchors')
    den,hit,both,strict=(zeros() for _ in range(4))
    pairs,success,early,late=(matrix() for _ in range(4))
    for t,group in enumerate(grid):
        start,stop=bounds[t]
        index=build(group,med)
        for s,j,x,y,L,R,full,half in records:
            if x<start or y>stop:continue
            o=(t-s)%G
            yes,anyspan=query(index,j,L,R)
            den[o]+=1
            hit[o]+=yes
            both[o]+=anyspan
            pairs[s][t]+=1
            success[s][t]+=yes
            if full:
                strict[o]+=yes
                if half==0:early[s][t]+=yes
                if half==1:late[s][t]+=yes
    empty=zero=0
    for s,t in combinations(range(G),2):
        if pairs[s][t]+pairs[t][s]==0:empty+=1
        elif success[s][t]+success[t][s]==0:zero+=1
    need(len(records)==den[0] and all(0<=strict[o]<=hit[o]<=both[o]<=den[o]<=den[0] and
          strict[o]<=common<=den[o] for o in range(G)),'containment')
    return dict(run=i,kind=run['kind'],blocks=run['requested'],median_ns=med,gaps=len(gaps),
                raw=raw,untouched=untouched,local=len(records),common=common,den=den,hit=hit,both=both,
                strict=strict,emptyPairs=empty,noHit=zero,early=sum(counts[0]),late=sum(counts[1]),
                split=[panel(G,counts,early,late,u) for u in (1,4,8)],comparison=same_source(G,counts,early,late))
def aggregate(rows):
    need(len(rows)==8 and len({r['run'] for r in rows})==8 and all(sum(r['blocks']==n for r in rows)==2
         for n in (1,2,4,8)),'runs')
    total=lambda k:sum(r[k] for r in rows)
    def add(lists):return [sum(v) for v in zip(*lists,strict=True)]
    den,hit,both,strict=(add([r[k] for r in rows]) for k in ('den','hit','both','strict'))
    def bounds(num,div):
        from fractions import Fraction
        pairs=sorted((Fraction(num[d],div[d]),d) for d in range(1,G))
        return [[d,num[d],div[d]] for _,d in (pairs[0],pairs[84],pairs[-1])]
    split=[add([r['split'][j] for r in rows]) for j in range(3)]
    return dict(local=[hit[0],both[0],den[0]],next=[hit[1],both[1],den[1]],all=[sum(hit[1:]),sum(both[1:]),sum(den[1:])],
        range=bounds(hit,den),fixed=bounds(strict,[total('common')]*G),common=total('common'),
        zero_pairs=total('noHit'),available_pairs=len(rows)*G*(G-1)//2-total('emptyPairs'),
        early=total('early'),late=total('late'),split=split,comparison=add([r['comparison'] for r in rows]))
def run():
    m.manifest()
    fingerprint(r49/'gaps.json.gz','a33ad22c196ea5ef1ae31fae4186ddcf83477c8c6001c544a9444bc3ec344223')
    saved={r['run']:r for r in m.load(r49/'gaps.json.gz')['records']}
    doc,index=m.open_run()
    runs=[inspect(i,r,grid,saved[i]) for i,r,grid in m.expand(doc['runs'],index) if r['phase']=='observed']
    need(len(runs)==16 and set(saved)=={r['run'] for r in runs},'runs')
    return dict(runs=runs,summary={k:aggregate([r for r in runs if r['kind']==k]) for k in ('int8','fp4')})
if __name__=='__main__':
    manifest()
    out=run()
    need(m.compact(out)==m.compact(m.load(here/'offsets.json.gz')),'replay')
    print(json.dumps(out['summary']))
