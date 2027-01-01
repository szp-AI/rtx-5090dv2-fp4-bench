"""Tight bounds for the R143 two-stream CUDA event envelopes. CPU only.
All bounds concern bracketed intervals and the stated tolerance model.
"""
from pathlib import Path
from itertools import combinations,permutations
import json,sys,struct
HERE=Path(__file__).resolve().parent
PUB=HERE if (HERE/'event_floor.json').is_file()else HERE.parent/'public'
sys.path.insert(0,str(PUB))
from stream_protocol import need,OPS,encode,read,sha
LEFT=(1,2,5,6,7,8)
ROW=('overlap','union','uncovered','left','right','bracket')
JOBS=tuple((i,i+1) for i in (1,3,5,7))
TAGS=('Q',)+tuple(f'{c}/{k}'for k in ('a60','a69','xv32O3')for c in 'ASP')
TOL=2000
INF=10**13
GOAL=3352
BUDGET=4*OPS//(GOAL*1000)
def f32(n):
    value=struct.unpack('<f',struct.pack('<f',n/1000000))[0]
    return round(value*1000000)
def matrix(dual,total,spans,tol):
    need(type(dual)is bool and type(total)is int and total>0 and type(tol)is int and 0<=tol<=TOL,'arguments')
    need(type(spans)is list and len(spans)==4,'four jobs')
    m=[[0 if x==y else INF for y in range(10)]for x in range(10)]
    def add(i,j,v):m[i][j]=min(m[i][j],v)
    def measure(i,j,v):
        need(type(v)is int and 0<=v<1_200_000_000 and f32(v)==v,'event field')
        add(i,j,v+tol);add(j,i,min(0,tol-v))
    measure(0,9,total)
    for (i,j),s in zip(JOBS,spans):
        need(type(s)is list and len(s)==4 and type(s[2])is int and s[2]>0,'span')
        for (x,y),n in zip(((0,i),(0,j),(i,j),(j,9)),s):measure(x,y,n)
    add(5,2,0);add(7,6,0)
    if not dual:add(3,2,0);add(5,4,0)
    need(close(m),'inconsistent clocks')
    return m
def close(m):
    for k,w in enumerate(m):
        for r in m:
            n=r[k]
            for j in range(10):
                if (v:=n+w[j])<r[j]:r[j]=v
        if any(s[i]<0 for i,s in enumerate(m)):return False
    return True
def add(m,a,b,c):
    # One additional edge t[b]-t[a]<=c on an already closed network.
    if m[a][b]<=c:return True
    if c+m[b][a]<0:return False
    tail=[v+c for v in m[b]]
    for r in m:
        cost=r[a]
        for j in range(10):
            if (n:=cost+tail[j])<r[j]:r[j]=n
    return True
def orders(dual):
    if not dual:
        yield tuple(range(10))
        return
    for i,j in combinations(range(1,9),2):
        left=iter(LEFT)
        yield (0,)+tuple(3 if k==i else 4 if k==j else next(left) for k in range(1,9))+(9,)
def variables(order):
    v={k:[0]*10 for k in ROW}
    l=r=0
    for a,b in zip(order,order[1:]):
        if a in LEFT:l=1-l
        if a in (3,4):r=1-r
        for k,s in zip(ROW,(l*r,max(l,r),1-max(l,r),l,r,1)):
            v[k][a]-=s;v[k][b]+=s
    return v
def score(x):
    l=sum(x[i+1]-x[i]for i in (1,5,7))
    r=x[4]-x[3]
    common=sum(max(0,min(x[4],x[i+1])-max(x[3],x[i]))for i in (1,5,7))
    return dict(zip(ROW,(common,l+r-common,x[9]-l-r+common,l,r,x[9])))
def check(x,m):
    need(type(x)is list and len(x)==10 and x[0]==0 and all(type(t)is int for t in x),'witness')
    need(all(x[j]-x[i]<=m[i][j]for i in range(10)for j in range(10)),'event constraints')
def extreme(m,coeff,sign):
    # Sum of pairwise distance bounds is an upper certificate.
    # Enforce equality and exhibit an event vector attaining the certificate.
    a=[i for i,c in enumerate(coeff) if c==-sign]
    b=[i for i,c in enumerate(coeff) if c==sign]
    need(len(a)==len(b) and all(abs(q)<=1 for q in coeff),'unit costs')
    val,perm=min((sum(m[i][j]for i,j in zip(a,perm)),perm)for perm in permutations(b))
    q=[r[:]for r in m]
    for i,j in zip(a,perm):need(add(q,j,i,-m[i][j]),'attainment')
    x=q[0]
    check(x,m)
    need(sign*val==sum(c*s for c,s in zip(coeff,x)),'certified endpoint')
    return [sign*val,x]
def original(m,dual):
    if not dual:return [0,0]
    low=high=0
    for i in LEFT[::2]:
        low+=max(0,min(-m[4][0],-m[i+1][0])-max(m[0][3],m[0][i]))
        high+=max(0,min(m[0][4],m[0][i+1])-max(-m[3][0],-m[i][0]))
    return [low,min(high,m[3][4])]
def solve(dual,total,spans,tol=TOL):
    source=matrix(dual,total,spans,tol)
    n=0;ans={k:[None,None]for k in ROW}
    for order in orders(dual):
        m=[r[:]for r in source]
        if not all(add(m,b,a,0)for a,b in zip(order,order[1:])):continue
        n+=1
        for name,v in variables(order).items():
            for i,sign in enumerate((-1,1)):
                value,x=extreme(m,v,sign)
                need(score(x)[name]==value,'endpoint metric')
                cur=ans[name][i]
                if cur is None or sign*(value-cur[0])>0:ans[name][i]=[value,x]
    need(n>0,'no event order')
    simple=original(source,dual)
    bounds={k:[p[0]for p in v]for k,v in ans.items()}
    lo,hi=bounds['overlap']
    need(simple[0]<=lo<=hi<=simple[1],'enclosure')
    return dict(orders=n,original=simple,bounds=bounds,
      witness={k:[p[1]for p in v]for k,v in ans.items()},measurement=None)
def analyze(packet):
    tag=packet['tag']
    need(tag in TAGS,'R143 tag')
    return solve(tag.startswith('P/'),packet['event_ns'],packet['spans'])
def sample(t):
    need(len(t)==10 and t[0]==0,'counterfactual timestamps')
    return [f32(t[9]),[[f32(t[i]),f32(t[j]),f32(t[j]-t[i]),f32(t[9]-t[j])] for i,j in JOBS]]
def threshold():
    doc=read(PUB/'event_floor.json')
    one,many=doc['widths']
    need([one['batch'],many['batch']]==[1,4] and doc['unit_ops']==OPS and doc['target']==GOAL,'event basis')
    shortest=one['min_ns']
    need(4*shortest<=many['min_ns'] and many['gate_goal_ns'][1]==BUDGET,'fastest event per work unit')
    return dict(unit_ops=OPS,target=GOAL,budget_ns=BUDGET,event_count=doc['events'],best_one_ns=shortest,
      required_triplet_tops=GOAL*3//4,optimistic_ns=3*shortest,shortfall_ns=3*shortest-BUDGET,
      min_reduction_ppm=(10**6*(3*shortest-BUDGET)+3*shortest-1)//(3*shortest),
      best_milli_tops=(4*OPS)//(3*shortest),
      source=sha((PUB/'event_floor.json').read_bytes()))
if __name__=='__main__':
    if sys.argv[1:]:
        need(len(sys.argv)==3 and sys.argv[1]=='--packet','--packet JSON')
        print(encode(analyze(read(Path(sys.argv[2])))).decode())
    else:print('Conditional only',threshold())
