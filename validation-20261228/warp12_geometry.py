"""Extremal layouts for 12 independent K128 fragments per warp. CPU geometry only."""
from pathlib import Path
from itertools import combinations_with_replacement
from collections import Counter
import hashlib,json,sys
DIR=Path(__file__).resolve().parent
N=510
WARPS=2720
ORDER=('sum','peak')
def need(ok,msg):
    if not ok:raise ValueError(msg)
def enc(d):return json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def digest(b):return hashlib.sha256(b).hexdigest()
def parts(n,top):
    if not n:yield ()
    for k in range(min(n,top),0,-1):
        for p in parts(n-k,k):yield (k,)+p
def cost(r,c,p):
    return r+c,5*r+4*c+p,128*(r+c)+r+p
def point(k):
    # A lower bound per coordinate. A set of k cells must meet both dimensions.
    options=[cost(a,b,1)for a in range(1,9)for b in range(1,9)
             if max(a,b)<=k<=a*b and (k!=12 or a+b>=8)]
    return list(map(min,zip(*options)))
def plus(seq):return list(map(sum,zip(*seq)))
def proof():
    good=[7,32,900] # best single 3x4, 4x3 has the same vector count
    floor=[8,35,1027] # any other single-panel layout
    gain=[2,11,259]
    compact=[10,45,1285]
    tab={i:point(i)for i in range(1,13)}
    need(tab[12]==floor,'other single shapes')
    options=[];ties=[];tiny=[]
    for q in parts(12,12):
        value=plus(tab[i]for i in q)
        mass=sum(min(2*i,12-i)for i in q)
        slack=[12*(x-y)-z*mass for x,y,z in zip(value,floor,gain)]
        need(min(slack)>=0,'per warp inequality')
        if max(slack)==0:ties.append(q)
        if value[0]<10 or value[1]<=45 or value[2]<1285:
            need(q in ((12,),(11,1),(10,2)),'compact support')
            if q==(10,2):need(value==compact,'two-cell transfer')
            tiny.append(q)
        options.append((q,mass,value))
    need(len(options)==77 and len(tiny)==3,'all fragment partitions')
    # At most four 7-vector warps on each panel. Their row and column
    # counts total 7 each. Every row and column is used by at most two.
    need(5*7>2*(8+8),'row/column incidence')
    limit=4*N
    # Every panel has total mass at least 8 because 64 mod 12 == 4.
    # Check the inequality independently for any list of panel degrees.
    f=[0]
    for i in range(1,65):
        f.append(min(f[i-j]+min(2*j,12-j)for j in range(1,min(12,i)+1)))
    need(f[64]==8,'panel charge')
    totals=[limit*a+(WARPS-limit)*b+8*N*z//12 for a,b,z in zip(good,floor,gain)]
    # A 45-word cap permits only a single panel, 11+1 or 10+2.
    # Credit each warp to the panel holding at least 10 of its cells.
    # If every primary had 11+, only five per panel could fit.
    need(5*N<WARPS and 7*10>64,'six primaries forced somewhere')
    # For six primaries at least eight cells must be sent elsewhere.
    # For four transfers of exactly two, four 2x5 rectangles occupy
    # every row, so the two remaining 12s cannot use four columns.
    rows=[]
    for h in range(7):
        choices=[]
        for m in combinations_with_replacement([10,11,12],h):
            if sum(m)>64:continue
            a,b,c=(m.count(j)for j in (10,11,12))
            if a>4:continue
            if h==6 and a==4 and c==2:
                chosen=[[7,33,901]]*2
            else:chosen=[good]*min(4,c)+[floor]*max(0,c-4)
            chosen+=a*[compact]+b*[[9,42,1158]]
            choices.append(plus(chosen)if h else [0]*3)
        rows.append(list(map(min,zip(*choices))))
    slope=[u-v for u,v in zip(rows[6],rows[5])]
    for h,w in enumerate(rows):
        need(all(x>=base+(h-5)*s for x,base,s in zip(w,rows[5],slope)),'panel minorant')
    tight=[x*N+(WARPS-5*N)*s for x,s in zip(rows[5],slope)]
    return dict(partitions=len(options),certificate=digest(enc(options)),equality=ties,
           panel_mass=f[64],limit_7=limit,compact_partitions=tiny,primary=rows,
           minima=dict(sum=totals,peak=tight),least_peak=compact)
def rectangle(p,r,c,h,w):
    return [(p,r+i,c+j)for i in range(h)for j in range(w)]
def layout(kind,j):
    need(kind in ORDER and 0<=j<WARPS,'layout')
    a=rectangle
    m=2040 if kind=='sum' else 1360
    if j<m:
        i,z=divmod(j,4)
        p=i if kind=='sum'else i//2*3+i%2
        return a(p,z//2*3,z%2*4,3,4)
    j-=m
    g,z=divmod(j,2)
    if j<340:return a(3*g+z,6,0,2,6)
    j-=340
    g,z=divmod(j,2)
    if kind=='sum':
        return a(3*g+2,6,z*4,2,4)+a(3*g+z,6,6,2,2)
    if j<340:return a(3*g+2,z*4,5,4,3)
    g,z=divmod(j-340,4)
    return a(3*g+2,z*2,0,2,5)+a(3*g+z//2,6+z%2,6,1,2)
def inspect(kind,fn=layout):
    seen=set();counts=[];rows=[];shape=Counter()
    for j in range(WARPS):
        q=fn(kind,j)
        need(len(q)==len(set(q))==12 and seen.isdisjoint(q),'one writer')
        seen.update(q)
        need(all(0<=p<N and 0<=a<8 and 0<=b<8 for p,a,b in q),'panel index')
        a=len({(p,t)for p,t,_ in q})
        b=len({(p,u)for p,_,u in q})
        n=len({p for p,_,_ in q})
        counts.append(cost(a,b,n))
        shape[f'{a}+{b}/{n}']+=1
        rows.append([64*p+8*t+u for p,t,u in q])
    need(len(seen)==N*64,'coverage')
    return dict(shape=shape,totals=plus(counts),peak=list(map(max,zip(*counts))),mapping=digest(enc(rows)))
def report():
    doc=proof()
    plans={k:inspect(k)for k in ORDER}
    for k,s in plans.items():need(doc['minima'][k]==s['totals'],'attained')
    need(plans['peak']['peak']==doc['least_peak'],'simultaneous peaks')
    return dict(schema='warp12-geometry-1',proof=doc,plans=plans,words=WARPS*12*128,
        instructions=WARPS*12*65536,operations=WARPS*12*65536*32768,hardware=None)
if __name__=='__main__':
    need(sys.argv[1:]in ([],['--freeze']),'mode')
    q=report();file=DIR/'warp12_geometry.json'
    if len(sys.argv)>1:
        with file.open('xb')as f:f.write(enc(q))
    need(enc(q)==file.read_bytes(),'geometry')
    print('CPU only',q['proof']['primary'],q['plans'])
