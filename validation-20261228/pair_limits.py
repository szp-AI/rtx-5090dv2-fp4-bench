"""Additional consistency tests for anonymous Windows engine counts.
Always apply the original complete audit and its local seal separately.
"""
from pathlib import Path
import sys,gzip,json
HERE=Path(__file__).resolve().parent
def need(ok,msg):
    if not ok:raise ValueError(msg)
def counts(v,maxlen):
    return type(v)in (tuple,list) and len(v)==maxlen and all(type(x)is int and 0<=x<2**53 for x in v)
def shape(x,y,j,w,z,n):
    """The full engine census includes the rows of the target adapter."""
    need(max(w,z)<=n<=w+z and n>0 and x<=w and y<=z and j<=min(x,y,w+z-n) and
        x+y-j<=n and (w>0)==(x>0) and (z>0)==(y>0) and
        (j>0)==bool(x and y),'target witness shape')
def full(row):
    """R117 style. Return the exact feasible inclusive range for the invalid-key union."""
    need(counts(row,9),'counts')
    a,b,x,y,i,j,w,z,n=row
    need(max(a,b,x,y,i,j)<2**31,'target count range')
    shape(x,y,j,w,z,n)
    need(x<=a<=w and y<=b<=z and j<=i<=min(a,b) and
         i<=w+z-n and a-i<=n-z and b-i<=n-w and a+b-i<=n,'target split')
    h=i-j;u=a-x;v=b-y
    need(h<=u+v,'not enough invalid sightings')
    lo=max(h,u+v-min(u,v,h))
    hi=n-max(j,x+y-i)
    need(0<=lo<=hi<n,'empty interval')
    return lo,hi
def witness(row,bad):
    """Construct the shared counts as [both good, left good, right good, both bad].
    Return counts only. No process or adapter identity is needed.
    """
    l,r=full(row)
    need(type(bad)is int and l<=bad<=r,'not realizable')
    a,b,x,y,i,j,w,z,n=row
    h=i-j;u=a-x;v=b-y
    # Use as many invalid targets as possible. Foreign keys make up any difference.
    d=max(0,i+j-x-y,u+v-bad)
    left=max(0,h-u,h-d-y+j)
    right=h-d-left
    other=bad-u-v+d
    need(min(left,right,d,other)>=0 and 0<=x-j-left<=a-i and 0<=y-j-right<=b-i
         and other<=n-a-b+i and left+right+d==h,'construction')
    return [j,left,right,d,other]
def projected(row):
    """Only valid target membership, global row sizes and previous protected keys."""
    need(counts(row,8),'shape')
    x,y,j,w,z,n,oldx,oldy=row
    shape(x,y,j,w,z,n)
    both=w+z-n
    ca=x-j;cb=y-j
    need(oldx<=ca and oldy<=cb,'old keys')
    ax,by=ca-oldx,cb-oldy
    la,lb=max(0,ca-(n-z)),max(0,cb-(n-w))
    need(la<=ax and lb<=by and la+lb<=both-j,'protected key would have to be invalid')
    l=la+lb
    r=n-(x+y-j)+min(both-j,ax+by)
    need(0<=l<=r<n,'projected bounds')
    return l,r
def full_trace(targets,queries):
    need(type(targets)is list and type(queries)is list and len(targets)==len(queries)>0,'trace length')
    for row,query in zip(targets,queries,strict=True):
        need(counts(row,6) and counts(query,10),'query fields')
        _,mask,_,_,_,_,w,z,n,bad=query
        need(mask==int(w>0)+2*int(z>0),'channel mask')
        witness([*row,w,z,n],bad)
    return len(queries)
def target_trace(history,queries,samples):
    """Supplement the bound_pair audit with implicit invalid counts from the original samples."""
    need(len(history)==len(queries)>0 and samples,'trace')
    previous=set()
    k=0
    for index,s in enumerate(samples):
        bad=s['retry_bad']
        need(type(bad)is int and bad>=0 and (index or not bad),'unprompted retry')
        for actual in ([bad,0] if bad else [0]):
            need(k<len(queries) and counts(queries[k],5) and queries[k][0]==index,'reading index')
            _,w,z,n,_=queries[k]
            left,right=map(set,history[k])
            row=[len(left),len(right),len(left&right),w,z,n,len((left-right)&previous),len((right-left)&previous)]
            lo,hi=projected(row)
            need(lo<=actual<=hi,'invalid status count incompatible with target labels')
            previous=left|right
            k+=1
    need(k==len(queries),'extra readings')
    return k
def read(path):
    raw=Path(path).read_bytes()
    return json.loads(gzip.decompress(raw) if raw.startswith(b'\x1f\x8b') else raw)
def review(kind,d,extra=None):
    if kind=='scope':
        need(extra is not None,'scope evidence')
        return target_trace(extra['target'],d['pdh_pair']['reads'],d['samples'])
    if kind=='r120':
        need(extra is None,'unexpected second file')
        target=d['identity']
    else:
        need(kind=='r118' and extra is not None,'expected R118 receipt')
        target=extra['board']
    return full_trace(target['observations'],d['paired_queries'])
if __name__=='__main__':
    need(len(sys.argv)in (3,4),'variant and files')
    print('Count consistency only',review(sys.argv[1],*[read(v) for v in sys.argv[2:]]))
