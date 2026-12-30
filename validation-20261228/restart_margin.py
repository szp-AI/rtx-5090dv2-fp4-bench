"""Conditional restart and arbitrary-length segment budgets. No device calls."""
from pathlib import Path
from fractions import Fraction as F
from itertools import accumulate,product
from collections import Counter
from bisect import bisect_left
from math import comb
import json,sys,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE if (HERE/'pm_bands.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(ROOT)]
from pm_bands import traces,prefix,need,H,W
G=4096
STEP=510*4*16*16
OPS=G*STEP*W
MAX=356515840
LIMIT=MAX//STEP
SPLITS=(16,24,31,32,64)
DELAY=(0,10000,25000,50000,75000,100000)
TAIL=(2300,2375,3352)
OUT=HERE/'restart_margin.json'
PINS={'design104.json':'3871948e565fbed1bd629dedcb224f2af42f49c7a964619c08bff0a03a6a3161',
      'prefix104.json':'83803826f8918886be83bb982f788e88375dcb095a968369622977cdbeb664c6'}
def raw(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def sha(b):return hashlib.sha256(b).hexdigest()
def file(p,k):
    data=(p/'r104'/k).read_bytes()
    need(sha(data)==PINS[k],'pinned source '+k)
    return json.loads(data)
def windows(n):return [G*(i+1)//n-G*i//n for i in range(n)]
def spans(grid):
    t,n,live=prefix(grid)
    a=live[0]
    need(n[-1]==MAX,'rank limit')
    out=[]
    for i in range(LIMIT+2):
        k=bisect_left(n,min(i*STEP,MAX))
        out.append((max(0,t[k-1]-t[a+1]),t[k]-t[a]) if i else (0,0))
    return out
def bounds(tables):
    return [(min(r[0] for r in col),max(r[1] for r in col)) for col in zip(*tables,strict=True)]
def margin(cuts,cost):
    return F(OPS-H*sum(cost[k] for k in cuts),H*(len(cuts)-1))
def ratio(f):return [f.numerator,f.denominator]
def parts(p):
    rows=[spans(z) for z in traces(p)[0]]
    table=bounds(rows)
    d=file(p,'design104.json');q=file(p,'prefix104.json')
    need(d['device_run'] is q['device_run'] is False and d['logical']==OPS and
        d['tensor']==G*STEP and d['grid']==510 and d['threads']==128 and d['words']==4177920,'work')
    old=set()
    for c in SPLITS:
        cuts=windows(c)
        old.update(cuts)
        seg=d['segments']['c'+str(c)]
        need(seg['iterations']==[k*16 for k in cuts] and seg['tensor']==[k*STEP for k in cuts] and
             seg['extra_result_bytes']==(c-1)*8*d['words'],'actual splits')
    need(q['sweep']==[7,128] and len(q['projected'])==122,'range')
    def elapsed(k,a):return [sum(a[h][s] for h in windows(k)) for s in range(2)]
    for c,r in enumerate(q['projected'],7):
        need(r['n']==c and r['combined_ns']==elapsed(c,table) and
             r['segments_ns']==[elapsed(c,t) for t in rows] and
             r['spare_ns_per_boundary']==ratio(margin(windows(c),[v for u,v in table])),'uniform comparison')
    return rows,table,sorted(old)

def optimize(cost,allowed):
    # For trial price r per extra launch, minimize sum(cost + r), without rounding.
    # At equality the shortest path is itself a global certificate.
    r=margin(windows(31),cost)
    for _ in range(G):
        den=r.denominator;num=r.numerator
        edges=[(k,cost[k]*den+num) for k in allowed]
        D=[0];ends=[[]];counts=[1]
        for i in range(1,G+1):
            best=None;ties=[]
            for k,a in edges:
                if k>i:break
                if D[i-k] is None:continue
                v=D[i-k]+a
                if best is None or v<best:best=v;ties=[k]
                elif best==v:ties.append(k)
            D.append(best);ends.append(ties)
            counts.append(sum(counts[i-k] for k in ties))
        k=G;sample=[]
        while k:
            j=ends[k][0];sample.append(j);k-=j
        new=margin(sample,cost)
        if new==r:break
        need(new>r,'monotone ratio')
        r=new
    need(D[G]*H==OPS*den+num*H,'optimality')
    # Every member of a tied multiset can be moved to the last position.
    # Reconstruct each multiset in increasing order exactly once.
    def walk(i,low,seen):
        if i==0:
            yield [[k,v] for k,v in sorted(Counter(seen).items())]
        else:
            for k in ends[i]:
                if k>=low:yield from walk(i-k,k,seen+[k])
    recipes=list(walk(G,1,[]))
    def orders(recipe):
        m=0;s=1
        for _,count in recipe:
            s*=comb(m+count,count);m+=count
        return s
    need(sum(map(orders,recipes))==counts[G],'all ordered optima')
    return dict(fee=ratio(r),ways=str(counts[G]),recipes=recipes,
                ns=[sum(cost[k]*m for k,m in r0) for r0 in recipes],potential=sha(raw(D)))
def chain(cuts,ranges,step=STEP,maximum=MAX):
    # Keep the extrapolated work separate. Only ranges with 0 unmatched work are covered.
    edge=[0,*accumulate(cuts)]
    dp=[{(0,0):[0,0,1]}]+[{} for _ in cuts]
    for i in range(1,len(edge)):
        target=dp[i]
        for j in range(i):
            k=edge[i]-edge[j]
            left=max(0,k*step-maximum)
            a,b=ranges[-1 if left else k]
            for (count,q),(lo,hi,n) in dp[j].items():
                key=count+1,q+left
                if key not in target:target[key]=[lo+a,hi+b,n]
                else:
                    prior=target[key]
                    prior[0]=min(lo+a,prior[0])
                    prior[1]=max(hi+b,prior[1])
                    prior[2]+=n
    z=dp[-1]
    for k in range(1,len(cuts)+1):
        need(sum(v[2] for (m,t),v in z.items() if k==m)==comb(len(cuts)-1,k-1),'join count')
    return z
def describe(c,tab):
    valid=sorted((n,a,b,str(num)) for (n,u),(a,b,num) in tab.items() if u==0)
    need(len(valid)>0 and valid[-1][0]==c,'covered')
    def at(delay):
        tax=delay*(c-1)
        possible=min((n for n,a,b,num in valid if H*(a+tax)<OPS),default=None)
        failed=max((n for n,a,b,num in valid if H*(b+tax)>OPS),default=valid[0][0]-1)
        safe=failed+1 if failed<c else None
        cap=[]
        for v in TAIL:
            # Limit on the assumed throughput for only the part beyond the stored ranks.
            cap.append(min((k for (k,t),(a,b,num) in tab.items()
                if (OPS-H*(a+tax))*1000*v>t*W*H),default=None))
        return [delay,possible,safe,*cap]
    examples=[at(d) for d in DELAY]
    bound=examples[0][1] or c+1
    # Sharp necessary pooled tail rate below the fully covered minimum.
    need(c==16 or bound<=c,'scenario')
    options=[(F(t*W*H,OPS-H*a),k,t,a) for (k,t),(a,b,n) in tab.items() if t and k<bound and H*a<OPS]
    v,k,t,a=min(options)
    return dict(masks=str(1<<(c-1)),within=str(sum(int(r[3]) for r in valid)),intervals=[list(v) for v in valid],
        tests=examples,tail=[k,t,a,v.numerator//v.denominator],cases=len(tab),
        states=sha(raw([[k,t,a,b,str(n)] for (k,t),(a,b,n) in sorted(tab.items())])))
def build(p):
    rows,tab,known=parts(p)
    cost=[v for u,v in tab];all_sizes=range(1,LIMIT+1)
    ref=max((margin(windows(n),cost),n) for n in range(7,129))
    need(ref[1]==31,'reference')
    opt=optimize(cost,all_sizes)
    subset=optimize(cost,known)
    test=[]
    for i,hold in enumerate(rows):
        projected=[b for a,b in bounds(rows[:i]+rows[i+1:])]
        result=optimize(projected,all_sizes)
        fee=[]
        for recipe in result['recipes']:
            cuts=[k for k,m in recipe for _ in range(m)]
            fee.append(ratio(margin(cuts,[b for a,b in hold])))
        test.append(dict(omitted=i,trained=result,other=fee))
    return dict(gpu_run=False,observed_tops=None,groups=G,instruction_step=STEP,words=4177920,
        instruction_limit=MAX,ops=OPS,ops_per_ns=H,checked=122,old_steps=known,
        base=dict(count=31,fee=ratio(ref[0]),ns=sum(cost[k] for k in windows(31))),
        old=subset,optimal=opt,omissions=test,grid=sha(raw(rows)),tail_assumptions=list(TAIL),
        cuts={str(c):describe(c,chain(windows(c),tab)) for c in SPLITS},source=PINS)
def test():
    # Compare the dynamic program and every independent boundary mask on tiny cases.
    total=0
    for n in range(1,10):
        for j in range(4):
            sizes=[(i*i+j)%4+1 for i in range(n)]
            ranges=[(v*v+v,2*v*v+3) for v in range(6)]
            expected={}
            for mask in product((0,1),repeat=n-1):
                runs=[];k=sizes[0]
                for h,w in zip(mask,sizes[1:]):
                    if h:runs.append(k);k=w
                    else:k+=w
                runs.append(k)
                key=(len(runs),sum(max(0,h*3-14) for h in runs))
                vals=[sum(ranges[min(5,v)][s] for v in runs) for s in range(2)]
                z=expected.setdefault(key,[10**10,0,0])
                z[0]=min(z[0],vals[0]);z[1]=max(z[1],vals[1]);z[2]+=1
                total+=1
            need(expected==chain(sizes,ranges,3,14),'small enumeration')
    return total
def brief(d):
    return dict(base=d['base'],known=d['old']['fee'],best=d['optimal']['fee'],tail=d['tail_assumptions'],
        rows={k:{u:v[u] for u in ('masks','within','tests')} for k,v in d['cuts'].items()})
if __name__=='__main__':
    need(len(sys.argv)==3 and sys.argv[1] in ('--verify','--build'),'host mode and direct data root')
    v=build(Path(sys.argv[2]));b=raw(v)+b'\n'
    if sys.argv[1]=='--build':
        with OUT.open('xb') as f:f.write(b)
    need(OUT.read_bytes()==b and test()==2044,'whole proof and enumeration')
    print('Conditional budget only',v['optimal']['recipes'],sha(b))
