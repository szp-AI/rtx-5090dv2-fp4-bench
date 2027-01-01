"""Synthetic enumeration of valid and invalid keys. No polling, GPU calls or host identity."""
from pathlib import Path
from itertools import product
from collections import Counter
import sys,argparse,json,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
import pair_limits as p
from pair_limits import need
REV='69211766432bcb248a1cfe1497b91ca263619c0c'
PIN={'engine117.py':'fb7622502915c10c41f21fbf11def8ce19008e5986c73d7160e0141558e684af',
     'bind117.py':'0a3aba34603b9777f66a08be348d55d2bf1d32f1e161c7c68f74b69547e25b0e'}
def permitted(x,y,j,w,z):
    return (w>0)==(x>0) and (z>0)==(y>0) and bool(x or y) and (j>0)==bool(x and y)
def old(r):
    a,b,x,y,i,j,w,z,n,bad=r
    return permitted(x,y,j,w,z) and x<=a<=w and y<=b<=z and j<=min(x,y) and j<=i<=min(a,b) and (
      i-j<=(a-x)+(b-y) and (a-x)+(b-y)-min(a-x,b-y,i-j)<=bad<=n and
      i<=w+z-n and a+b-i<=n and a-i<=n-z and b-i<=n-w)
def optional(f,*x):
    try:return f(*x)
    except ValueError:return None
def load_release(root):
    folder=root/'r117'
    for f,h in PIN.items():
        need(hashlib.sha256((folder/f).read_bytes()).hexdigest()==h,'pinned checker')
    sys.path.insert(0,str(folder))
    import engine117
    def actual(r):
        a,b,x,y,i,j,w,z,n,bad=r
        mask=(w>0)+2*(z>0)
        v=optional(engine117.review,[[a,b,x,y,i,j]],[[0,mask,0,1,100000002,100000003,w,z,n,bad]])
        return v is not None
    return actual
def key(target,left,right):
    w=int(bool(left));z=int(bool(right));x=int(target and left==1);y=int(target and right==1)
    return (w*target,z*target,x,y,w*z*target,x*y,w,z,max(w,z),int(left==2 or right==2))
def fixed(actual=None):
    states=[[key(int(i<3),a,b) for a,b in product(range(3),repeat=2)]for i in range(5)]
    seen=set();count=0
    for s in product(*states):
        count+=1
        r=tuple(map(sum,zip(*s)))
        if permitted(*r[2:4],r[5],r[6],r[7]):seen.add(r)
    proposals={(*r[:-1],j)for r in seen for j in range(r[8]+1)}
    if actual:need(all(actual(r)==old(r)for r in proposals),'original mirror')
    before={r for r in proposals if old(r)}
    now={r for r in before if optional(p.witness,r[:-1],r[-1]) is not None}
    need(now==seen,'corrected cases')
    return [count,len(seen),len(proposals),len(before),len(before-now),len(seen-now),len(now-seen)]
def append(rows,items):
    return {tuple(a+b for a,b in zip(x,y))for x in rows for y in items}
def variants():
    full=set();proj=set()
    for a,b in product(range(3),repeat=2):
        if not (a or b):continue
        for t in (0,1):
            row=key(t,a,b);full.add(row)
            _,_,x,y,_,j,w,z,n,bad=row
            for known in range(2 if x+y==1 and not bad else 1):
                proj.add((x,y,j,w,z,n,x*known,y*known,bad))
    return full,proj
def possible(n,short):
    for w,z in product(range(n+1),repeat=2):
        if w+z<n:continue
        for x in range(int(w>0),w+1):
            for y in range(int(z>0),z+1):
                for j in range(int(bool(w*z)),min(x,y,w+z-n)+1):
                    if x+y-j>n:continue
                    if short:
                        for l,r in product(range(x-j+1),range(y-j+1)):
                            yield (x,y,j,w,z,n,l,r)
                    else:
                        for a,b in product(range(x,w+1),range(y,z+1)):
                            for i in range(j,min(a,b,w+z-n)+1):
                                yield (a,b,x,y,i,j,w,z,n)
def explore(nmax=6):
    allkeys,anokeys=variants()
    full={(0,)*10};part={(0,)*9};rows=[]
    for n in range(1,nmax+1):
        full=append(full,allkeys);part=append(part,anokeys)
        target={r for r in full if permitted(r[2],r[3],r[5],r[6],r[7])}
        compact={r for r in part if permitted(r[0],r[1],r[2],r[3],r[4])}
        line=[n]
        for brief,truth,fn in [(False,target,p.full),(True,compact,p.projected)]:
            tested=before=0;hits=set()
            for v in possible(n,brief):
                edge=optional(fn,v)
                tested+=n+1
                if not brief:before+=sum(old((*v,i)) for i in range(n+1))
                if edge is None:continue
                lo,hi=edge
                for i in range(lo,hi+1):
                    if not brief:p.witness(v,i)
                    hits.add((*v,i))
            need(hits==truth,'enumerated interval')
            line.extend([tested,len(truth)])
            if not brief:line.append(before-len(truth))
        rows.append(line)
    return rows
def examples():
    rejects=0
    for v,chosen in [([3,3,2,2,3,1,3,3,3],1),([2]*9,1)]:
        need(old([*v,chosen]) and optional(p.witness,v,chosen)is None,'old false positive')
        rejects+=1
    # The same labels and raw row counts. Only the earlier target set changes.
    need(p.projected([2,1,1,2,2,2,0,0])==(1,1),'required invalid on a new key')
    need(optional(p.projected,[2,1,1,2,2,2,1,0]) is None,'invalid on an old key')
    samples=[dict(retry_bad=0),dict(retry_bad=1)]
    readings=[[0,1,1,1,1],[1,2,2,2,1],[1,2,1,2,1]]
    hist=[[[0],[0]],[[0,1],[0]],[[0,1],[0]]]
    need(p.target_trace(hist,readings,samples)==3,'retry trace')
    for h,r,s in [(hist,readings[:2],samples), (hist,readings,[dict(retry_bad=0)]*2),
            (hist,readings[:2]+[readings[1]],samples),
            ([[[1],[1]]]+hist[1:],readings,samples),
            (hist,readings,[dict(retry_bad=1)]*2)]:
        need(optional(p.target_trace,h,r,s)is None,'bad trace')
        rejects+=1
    v=[2,2,2,2,2,2]
    for bad in [1,-1,True,0.0,2**53]:
        need(optional(p.full_trace,[v],[[0,3,0,1,2,3,2,2,2,bad]])is None,'bad field')
        rejects+=1
    return rejects
def test(actual=None):
    return dict(schema='valid-union-1',device=False,operations=0,release=REV,pinned=PIN,
                fixed=fixed(actual),enumerated=explore(),negatives=examples())
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--release',type=Path)
    ap.add_argument('--write',action='store_true')
    args=ap.parse_args()
    q=test(load_release(args.release) if args.release else None)
    f=p.HERE/'pair_limits.json'
    if args.write:
        need(args.release is not None,'pin')
        with f.open('x',encoding='ascii',newline='\n')as out:out.write(json.dumps(q,separators=(',',':'),sort_keys=True)+'\n')
    need(p.read(f)==q,'reference')
    print('Cases',q['fixed'],q['enumerated'],q['negatives'])
