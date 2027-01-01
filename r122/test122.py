"""Independent enumerations from raw instance states and from paired-status multisets."""
import sys,itertools,json,gzip
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from range122 import ROOT,HERE,engine,epoch,review,bounds,audit,gate,need
sys.path.insert(0,str(ROOT/'r78'))
import paired78
def state(k,v,t=3):
    # Values are 0 absent, 1 healthy, 2 invalid. The final two names are on another board.
    a,b=[{i for i,s in enumerate(z) if s} for z in (k,v)]
    x,y=[{i for i,s in enumerate(z[:t]) if s==1} for z in (k,v)]
    if not (x or y) or (a and not x) or (b and not y) or (x and y and not x&y):return None
    aa=a&set(range(t));bb=b&set(range(t))
    bad={i for i,z in enumerate(zip(k,v)) if 2 in z}
    return tuple(map(len,(aa,bb,x,y,aa&bb,x&y,a,b,a|b,bad)))
def entries(k):
    a,b,x,y,i,j,w,z,n,bad=k
    m=int(w>0)+2*int(z>0)
    return [a,b,x,y,i,j],[0,m,0,1,paired78.MIN_RETRY+1,paired78.MIN_RETRY+2,w,z,n,bad]
def families():
    vectors=list(itertools.product(range(3),repeat=5))
    legal=set();total=matched=0
    for u,v in itertools.product(vectors,repeat=2):
        total+=1
        k=state(u,v)
        if k:
            matched+=1
            legal.add(k)
    return total,matched,legal
def check(k,fn):
    row,q=entries(k)
    try:
        paired78.rule(q,3)
        fn([row],[q])
        return True
    except ValueError:return False
def compare(legal,expected):
    import hashlib
    lines=sorted(','.join(map(str,q))+'\n' for q in legal)
    need(hashlib.sha256(''.join(lines).encode()).hexdigest()==expected,'tuple set')
def wide():
    # Counts are invariant under simultaneous renaming inside each class.
    # Enumerate multisets instead of all 9**8 labelled assignments.
    pairs=list(itertools.product(range(3),repeat=2))
    extra=list(itertools.combinations_with_replacement(pairs,3))
    z=set()
    for u in itertools.combinations_with_replacement(pairs,5):
        for v in extra:
            a,b=zip(*(u+v))
            k=state(a,b,5)
            if k:z.add(k)
    need(len(z)==28290,'wider set')
    compare(z,'c04f0e5fd506919abbe237566f7691c1a50099d8036ce7ddb4de757509453f67')
    passed=0
    for seed in {k[:-1] for k in z}:
        for val in range(seed[-1]+1):
            k=seed+(val,)
            got=check(k,review)
            need(got==(k in z),'wider bad count')
            passed+=int(got)
    need(passed==len(z),'wider acceptance')
    print('Wide check',passed)
def witnesses():
    total,matched,legal=families()
    compare(legal,'39ec49b8f6d81789eadd6cb46ee1bbf681348cd333380d58f0ecd37854c7cecf')
    cases=sorted({k[:-1]+(r,) for k in legal for r in range(k[-2]+1)})
    old=new=fp=fn=low=high=0
    for k in cases:
        row,q=entries(k)
        was=check(k,engine.review);now=check(k,review)
        old+=was;new+=now
        if was and k not in legal:
            lo,hi=bounds(row,q)
            low+=int(k[-1]<lo);high+=int(k[-1]>hi)
        fp+=int(now and k not in legal);fn+=int(not now and k in legal)
    need(total==59049 and len(legal)==1167 and old-new==780 and low+high==780 and not fp+fn,'enumeration')
    return dict(pairs=total,admissible=matched,tuples=len(legal),candidates=len(cases),accepted117=old,
        accepted122=new,below=low,above=high,false_accept=fp,false_reject=fn,device=False)
def reject(f,*args):
    try:f(*args)
    except ValueError:return
    raise AssertionError('accepted malformed counts')
def edges():
    # 3 target names, 2 shared, 1 healthy in both. No other names.
    small=(2,3,2,2,2,1,2,3,3,1)
    r,q=entries(small)
    doc=dict(samples=[{}]*13,paired_queries=[q])
    board=epoch.evidence(doc,[r],18,2)
    pack=lambda x:gzip.compress(json.dumps(x).encode(),mtime=0)
    unpack=lambda x:json.loads(gzip.decompress(x))
    need(audit(board,doc)==gate(pack(doc),pack(dict(board=board)),unpack),'compressed link')
    reject(review,[r],[]);reject(review,[],[q])
    for pos in range(16):
        for bad in (1.0,True,None,-1,2**53):
            vals=r+q;vals[pos]=bad
            reject(review,[vals[:6]],[vals[6:]])
    for k in [(2,2,1,1,2,1,2,2,2,2),(3,3,2,2,3,1,3,3,3,1)]:
        v,w=entries(k)
        # Legacy agreement and a fresh summary do not make a false tuple feasible.
        d=dict(samples=[{}]*13,paired_queries=[w])
        note=epoch.evidence(d,[v],18,2)
        epoch.audit(note,d)
        reject(audit,note,d)
        reject(gate,pack(d),pack({'board':note}),unpack)
    h=2**31-1
    for bad in [h-1,h,h+1]:
        k=(h,h,h,h,h,h,2*h,2*h,2*h,bad)
        need(check(k,review)==(bad<=h),'large name set')
    print('Count fields, compressed receipt, both limits and large integers passed')
if __name__=='__main__':
    z=witnesses()
    print(json.dumps(z,sort_keys=True))
    edges()
    wide()
