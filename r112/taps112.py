"""Interleaved prefix reads for the frozen c31 chain. No CUDA calls."""
from pathlib import Path
from collections import Counter
from fractions import Fraction
import json,sys,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r106').is_dir() else HERE.parent/'release'
LOCKS={'r74':'9ffbc8146b8a79843f636ed21815ddb94ecd09c0450cf0610118b144bb07f7b2',
       'r104':'f60085cf91413e4281de8f88ba9da5bb7389e43586442c0d23141d12dc941bab',
       'r106':'eec1f5f398c7a77feb3ed2518ddc8408e5ee0a6d4892a8d066a10533bcbdb4a8'}
def need(x,s):
    if not x:raise ValueError(s)
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(d):return json.dumps(d,separators=(',',':'),sort_keys=True,allow_nan=False).encode('ascii')
def read(f,h):
    need(f.is_file() and not f.is_symlink(),'path')
    b=f.read_bytes()
    need(sha(b)==h,'frozen file '+f.name)
    return b
def pin():
    for d,code in LOCKS.items():
        for row in read(ROOT/d/'SHA256SUMS',code).decode('ascii').splitlines():
            h,k=row.split('  ')
            need(Path(k).name==k and k not in ('','.','..'),'unsafe name')
            read(ROOT/d/k,h)
pin()
sys.path[:0]=[str(HERE),str(ROOT/'r106')]
import plan106 as r
PAD=16384
K=31
P=510
Q=K-1
J=P//Q
WORDS=8192
UNIT=J*WORDS*4
B=P*WORDS*4
OPS=70093866270720
FOLDS=(0,1,3,6)
ARGS=r.ARGS['c31']
need(J==17 and J*Q==P and B==16711680 and UNIT==557056 and WORDS*P==r.WORDS,'layout')
need(ARGS==[[8*((j+1)*4096//K-j*4096//K),int(j!=0)] for j in range(K)],'frozen c31')
def prefix(j):
    need(type(j) is int and 0<=j<K,'step')
    return (j+1)*4096//K
def group(j,k,m,rotation):
    need(type(m) is int and m in FOLDS and all(type(x) is int for x in (j,k,rotation))
        and 0<=j<Q and 0<=k<m and 0<=rotation<Q,'coordinate')
    return (j+k*(Q//m)+7*rotation)%Q
def size(m):
    need(type(m) is int and m in FOLDS,'folds')
    return Q*2*PAD+m*B
def schedule(m,rot):
    """Each tuple gives a step, relative source and host byte offsets, and byte count."""
    n=size(m)
    need(type(rot) is int and 0<=rot<Q,'rotation')
    out=[];dest=0
    for j in range(Q):
        pieces=[(0,PAD),(PAD+B,PAD)]
        for k in range(m):pieces.append((PAD+group(j,k,m,rot)*UNIT,UNIT))
        for at,length in pieces:
            out.append([j,at,dest,length])
            dest+=length
    need(dest==n,'allocation')
    return out
def check(v,m,rot):
    need(enc(v)==enc(schedule(m,rot)),'order or span')
    end=0;book=[[] for _ in range(Q)]
    for j,src,dst,length in v:
        need(0<=src<src+length<=B+2*PAD and dst==end and dst+length<=size(m),'bounds')
        end+=length
        if length==UNIT:
            bucket,remain=divmod(src-PAD,UNIT)
            need(not remain and 0<=bucket<Q,'strip')
            book[bucket].append(j)
    for spans in book:
        need(len(spans)==m,'multiplicity')
        if spans:need(set(b-a for a,b in zip(spans,spans[1:]+[spans[0]+Q]))=={Q//m},'cadence')
    need(end==size(m),'coverage')
    return book
def packed(v):
    return [v.numerator,v.denominator]
def exposure(m):
    # Inputs can be different. A union here applies only to a fixed, repeatable position and step.
    slices=[check(schedule(m,t),m,t) for t in range(6)]
    hits=[Counter(i for b in slices for i in b[g]) for g in range(Q)]
    need(len(set(len(z) for z in hits))==1,'balanced coverage')
    each=len(hits[0])
    histogram=Counter(sum(int(b[g].count(i)) for b in slices) for g in range(Q) for i in range(Q))
    need(sum(histogram.values())==900 and sum(k*n for k,n in histogram.items())==6*m*Q,'coverage grid')
    need(each==min(6*m,30),'position coverage')
    return dict(per_word=m,repeatable_steps=each,one_shot_checks=m*P*WORDS,one_shot_unchecked=(Q-m)*P*WORDS,
       hits_per_step_and_strip=sorted([[k,v] for k,v in histogram.items()]),
       plan=sha(enc([schedule(m,t) for t in range(Q)])),bytes=size(m),calls=Q*(2+m))
def project():
    a=json.loads((ROOT/'r74/analysis74.json').read_bytes())['duration']
    p=json.loads((ROOT/'r104/prefix104.json').read_bytes())
    unit=12552120+B+4*PAD
    need(a['ready'] and a['shots']==58944 and a['stages'][4]==[58944,512192,1027136,941184,30357356512],
      'R74 return stream')
    need(p['strongest_setup_margin']==K and p['device_run'] is False,'R104 condition')
    old=next(x for x in p['projected'] if x['n']==K)
    limit=Fraction(OPS,3352000)
    left=(limit-old['combined_ns'][1])/Q
    need(packed(left)==old['spare_ns_per_boundary'],'hypothetical budget')
    median=Fraction(a['stages'][4][2],2)
    modes={}
    for m in FOLDS:
        line=exposure(m)
        cost=median*size(m)/unit/Q
        line.update(linear_ns_per_boundary=packed(cost),room_ns_per_copy=packed((left-cost)/(2+m)))
        modes[str(m)]=line
    q=r.schema()
    return dict(frozen=LOCKS,source=sha((HERE/'taps112.py').read_bytes()),work=OPS,words=P*WORDS,
      device_run=False,measured_gain=None,observed_return_bytes=unit,observed_median_ns=int(median),
      idealized_left_ns_per_boundary=packed(left),folds=modes,program=q['arms'][q['keys']['c31']]['image'],
      outputs=q['outputs'][1:],arguments=ARGS,prefix=[prefix(t) for t in range(K)],guard=PAD,
      strips=Q,panels_per_strip=J,output_bytes=B,returned_prefix_bytes=UNIT)
if __name__=='__main__':
    need(sys.argv[1:] in (['--write'],['--verify']),'mode')
    raw=enc(project())+b'\n';dest=HERE/'layout112.json'
    if sys.argv[1]=='--write':
        with dest.open('xb') as z:z.write(raw)
    need(dest.read_bytes()==raw,'layout')
    print('Hypothetical return budgets and exact coverage only',sha(raw))
