"""Four positive coordinates distinguish any fixed collection of equal-weight R99 leaves."""
from fractions import Fraction
from math import gcd
import json,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
WORDS=510*128*64
K=1<<60
UNIT=1<<24
def need(x,why):
    if not x:raise ValueError(why)
def enc(z):return json.dumps(z,separators=(',',':'),sort_keys=True,allow_nan=False).encode('ascii')
def sha(b):return hashlib.sha256(b).hexdigest()
def chain(limit):
    need(type(limit) is int and limit in (14,20),'primitive edge cutoff')
    steps=sorted([(p,q) for p in range(1,limit) for q in range(1,limit+1-p)
        if gcd(p,q)==1],key=lambda pair:Fraction(*pair),reverse=True)
    x=128;y=x+sum(p for p,q in steps)
    first=y
    out=[(x,y)]
    for p,q in steps:
        x+=q;y-=p;out.append((x,y))
    need((x,y)==(first,128) and len(out)==(128 if limit==20 else 64) and x<=1000,'chain size')
    return steps,out
def axis(label):
    if label=='row':d,reps,stride,bias=20,17,6,8
    else:
        need(label=='col','axis')
        d,reps,stride,bias=14,30,4,15
    steps,arc=chain(d)
    F=1<<stride
    normals=[(F,1)]+steps+[(1,F)]
    bank=[]
    for b in range(reps):
        e=(b-bias)*stride
        u=1<<(60+e);v=1<<(60-e)
        for i,(x,y) in enumerate(arc):
            p,q=normals[i];r,s=normals[i+1]
            need(p*s-q*r>0 and p+r+q+s<=85,'local support')
            bank.append((x,y,e,x*u,y*v,(p+r)*v,(q+s)*u))
    return bank
def proof(label,all_pairs=False):
    bank=axis(label);points=[(p[3],p[4]) for p in bank]
    need(len(set(points))==len(points),'unique coordinates')
    edges=[(x1-x,y-y1) for (x,y),(x1,y1) in zip(points,points[1:])]
    need(all(dx>0 and dy>0 for dx,dy in edges) and
        all(ay*bx>by*ax for (ax,ay),(bx,by) in zip(edges,edges[1:])),'strictly decreasing slopes')
    smallest=None;worst=None;largest=0
    for i,(_,_,_,x,y,a,b) in enumerate(bank):
        f=a*x+b*y
        need(f%(K*K)==0 and 0<f<=85000*K*K,'normalization')
        largest=max(largest,f//(K*K))
        n=[v for v in (i-1,i+1) if 0<=v<len(points)]
        gap=min(a*points[j][0]+b*points[j][1]-f for j in n)
        need(gap>=K*K,'strict normal margin')
        if all_pairs:
            need(gap==min(a*u+b*v-f for u,v in points if (x,y)!=(u,v)),'all projections')
        if smallest is None or gap*smallest.denominator<f*smallest.numerator:
            smallest=Fraction(gap,f);worst=i
    return dict(count=len(bank),normal_upper=largest,worst=worst,
         min_margin=[smallest.numerator,smallest.denominator],vectors=sha(enc(bank)),
         exponents=[bank[0][2],bank[-1][2]],pairs=len(bank)*(len(bank)-1))
def parameters(s):
    need(type(s) is int and s in (4,8,16,32),'width')
    depth=s.bit_length()-1
    # Positive operands, no underflow or overflow. Lower bound under round-to-nearest.
    num=(85000*s+1)*(UNIT-1)**depth
    den=85000*s*UNIT**depth
    need(num>den,'undetectable gap')
    h=65536//s
    need(h*1000<UNIT,'exact additions to leaves')
    return dict(parts=s,height=depth,steps=h,leaf_units=h*1000,margin_ppb=(num-den)*10**9//den)
def describe(all_pairs=False):
    row=proof('row',all_pairs);col=proof('col',all_pairs)
    need(row['count']*col['count']==WORDS,'cover')
    return dict(row=row,col=col,coordinates=4,positions=WORDS,
        checks=[parameters(s) for s in [4,8,16,32]],device=False)
if __name__=='__main__':
    print(enc(describe(True)).decode('ascii'))
