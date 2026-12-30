"""Exact finite factor comparisons for the captured launches. No device ceiling."""
from pathlib import Path
from fractions import Fraction as F
from math import isqrt
from bisect import bisect_left
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from basis98 import data,sha,enc,DIGEST,HERE,OPS,TARGET,T,SM,CLOCKS,need
S=10**6
MODES=['counted','paired','shorter']
C=F(32768*SM,10**6)
def fixed(v,s=S):
    v=F(v)*s
    return (v.numerator*2+v.denominator)//(v.denominator*2)
def up(v):
    return -(-v.numerator//v.denominator)
def factor(entry,j):
    label,v,times=entry
    e=v[0]
    p,*ref=times[j]
    d=[F(p),F(sum(ref),len(ref)),F(min(ref))]
    u=[1000*e/(t*SM) for t in d]
    return d,u
def features(rows,j):
    acc=[]
    for z,row in enumerate(rows):
        label,(e,a,t),temps=row
        d,u=factor(row,j)
        v=F(t,a)
        h=F(a,e)
        y=[OPS/(k*1000) for k in d]
        f=[C*x*v for x in u]
        need(all(z0==h*t0 for z0,t0 in zip(y,f)),'product')
        acc.append((label,d,u,v,h,y,f))
    return acc
def top(rows,func):return max(range(len(rows)),key=lambda i:func(rows[i]))
def describe(a,k,skip):
    n=len(a)
    i=top(a,lambda p:p[2][k]);j=top(a,lambda p:p[3])
    best=top(a,lambda p:p[6][k]);orig=top(a,lambda p:p[5][k])
    U=a[i][2][k];V=a[j][3];Y=C*U*V
    y=a[best][6][k]
    # Count exact ordered products by sorting the vertical factor.
    vs=sorted(p[3] for p in a)
    hits=[sum(n-bisect_left(vs,F(h)/(C*u[k])) for _,_,u,*_ in a) for h in (y,2375,3000,TARGET)]
    def point(q):
        label,d,u,v,h,base,f=a[q]
        return dict(at=label,raw=fixed(base[k]),active=fixed(f[k]),cycles=fixed(u[k]),
                    per_billion=fixed(v,10**9),util_ppm=fixed(h))
    def leave(which):
        other=[r for r in a if which(r)]
        return fixed(C*max(p[2][k] for p in other)*max(p[3] for p in other))
    omit=[leave(lambda r:r[0][0]!=x) for x in (65,71,78)]+[leave(lambda r:r[0][3]!=x) for x in range(3,9)]
    target=TARGET/Y
    both=isqrt((target.numerator*S*S)//target.denominator)
    if F(both*both,S*S)<target:both+=1
    need(F((both-1)**2,S*S)<target<=F(both**2,S*S),'equal changes')
    extra=max([U]+[p[k] for p in skip])
    return dict(direct=point(orig),same=point(best),horizontal=point(i),vertical=point(j),
                mixed=fixed(Y),mixed_with_E_only=fixed(C*extra*V),hits=hits,omit=omit,
                need_per_billion=up(F(TARGET,1)/(C*U)*10**9),need_cycles=up(F(TARGET,1)/(C*V)*S),
                factor_ppm=up(target*S),both_ppm=both,mixtures=n*n)
def make():
    rows,omitted=data()
    doc=dict(sources={str(k):v for k,v in DIGEST.items()},position_digest=sha(enc([rows,omitted])),
             counts=[len(rows),len(omitted)],sm=SM,operations=OPS,tensor=T,goal=TARGET,
             new_device_result=False,device_bound=False,clocks={})
    for j,clock in enumerate(CLOCKS):
        a=features(rows,j)
        skip=[factor(p,j)[1] for p in omitted]
        models={name:describe(a,k,skip) for k,name in enumerate(MODES)}
        # This misleading sensitivity is explicitly isolated: the timing
        # multiplier is now selected independently of its own E value.
        r=top(a,lambda p:p[1][0]/p[1][2])
        worst=a[r][1][0]/a[r][1][2]
        naive=C*max(p[2][0] for p in a)*max(p[3] for p in a)*worst
        # Keep index order fixed. Values for drawing are rounded only here.
        pts=[[p[0][0],p[0][3],p[0][4],fixed(p[3],10**9),fixed(p[4]),*[fixed(x) for x in p[2]]] for p in a]
        doc['clocks'][clock]=dict(models=models,
            unpaired=dict(at=a[r][0],ratio_ppm=fixed(worst),product=fixed(naive),admissible=False),
            plot_digest=sha(enc(pts)))
        if '--plot' in sys.argv:
            print(enc([clock,pts]).decode())
    return doc
if __name__=='__main__':
    target=HERE/'joint98.json'
    contents=make();v=enc(contents)+b'\n'
    if sys.argv[1:]==['--create']:
        with target.open('xb') as f:f.write(v)
    else:need(sys.argv[1:] in ([],['--plot']),'arguments')
    need(target.read_bytes()==v,'replay')
    if '--plot' not in sys.argv:
        for k,d in contents['clocks'].items():
            print(k,[x['mixed'] for x in d['models'].values()],'uncoupled',d['unpaired']['product'])
