"""Held-out transport replication. Two synthetic data sets, two nominally identical controls."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r70').is_dir() else HERE.parent/'release'
def need(ok,why):
    if not ok:raise ValueError(why)
def hexof(b):return sha256(b).hexdigest()
def encode(x):return json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')
def pinned(f,h):
    b=f.read_bytes()
    need(f.is_file() and not f.is_symlink() and hexof(b)==h,'dependency '+f.name)
    return b
PREVIOUS='4d45cef2dec51cd5bf811e6fd7935cdfb5ac25a8dd1bb816e2fc778bce299028'
def checked(dir,h):
    index=pinned(dir/'SHA256SUMS',h)
    names=set()
    for entry in index.decode('ascii').splitlines():
        sig,name=entry.split('  ')
        need(Path(name).name==name and name not in names,'file')
        pinned(dir/name,sig);names.add(name)
    need(names=={p.name for p in dir.iterdir() if p.is_file()}-{'SHA256SUMS'},'coverage')
checked(ROOT/'r70',PREVIOUS)
sys.path.insert(0,str(ROOT/'r70'))
import scheme70 as s
_,_,arm=s.imports()
import frames
from scheme70 import W,N,OPS
R40=s.MANIFEST
R66='f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344'
P40='a4aa1915d23843739a3eabecc8842fc403fbb62a59f041b4acbc64284bf9fb20'
P66='c585d433925eaec9f9ebceab7ff2794aa3464a754e402427f5d0cf83c51f1f70'
SETS=['first','second']
TAGS=['base','late','aa','both']
FIRST=81920
LENGTH=128
UNIQUE=N+4*LENGTH
COUNT=4*UNIQUE
def plans():
    p=[json.loads(pinned(ROOT/'r40/plan.json',P40)),json.loads(pinned(ROOT/'r66/plan0.json',P66))]
    need({k for k in p[0] if p[0][k]!=p[1][k]}=={'seed','nonce','id'} and p[0].keys()==p[1].keys(),'plans')
    return p
def sources():
    return {f:hexof((HERE/f).read_bytes()) for f in ['plan73.py','hold73.py','review73.py']}
def schema():
    jobs={}
    for h,key in enumerate(SETS):
        group=[];orders=[]
        for i,t in enumerate(TAGS if not h else TAGS[::-1]):
            group.append(['warm',h,i,t,FIRST,N])
        for i in range(4):
            order=[TAGS[(k+(3-i if h else i))%4] for k in [0,1,3,2]]
            if h:order.reverse()
            orders.append(order)
            for tag in order:group.append(['paired',h,i,tag,FIRST+N+LENGTH*i,LENGTH])
        need(all(set(v)==set(TAGS) for v in zip(*orders,strict=True)),'balance')
        need(len(Counter((a,b) for v in orders for a,b in zip(v,v[1:])))==12,'predecessors')
        jobs[key]=group
    return dict(groups=jobs,prior=PREVIOUS,inputs=[R40,R66],plans=[P40,P66],
        controls=['base','aa'],tests=['late','both'],core=arm['image'],ids=[FIRST,FIRST+UNIQUE],
        replications=2,calibration_bp=100,improvement_bp=100,
        wins=6,omit_one=True,indifference_bp=50,tie_breaker='late',continuous=False)
def fixture(raw,j):
    need(j in (0,1) and len(raw)==(UNIQUE//N)*1088,'slice')
    ctx=frames.plan_context(plans()[j])
    pages={};roots={};pairs={};records=[None]*(FIRST//N)
    for n in range(UNIQUE//N):
        absolute=FIRST//N+n
        block=raw[n*1088:(n+1)*1088]
        part=[];log=bytearray()
        for k in range(N):
            i=absolute*N+k
            digest=block[64*k:64*k+64];wire=digest[:32];gold=digest[32:]
            pairs[i]=digest
            part.append((i,wire,gold));log.extend(wire+gold+gold)
        name=frames.batch(ctx,absolute,part)
        need(block[-32:]==name,'receipt index')
        roots[absolute]=block[-64:-32];pages[absolute]=hexof(block)
        log.extend(roots[absolute]*2+name*2);records.append(bytes(log))
    need(len(pairs)==UNIQUE and len(set(p[:32] for p in pairs.values()))==UNIQUE and
        len(set(p[32:] for p in pairs.values()))==UNIQUE,'unique')
    return dict(pairs=pairs,roots=roots,pages=pages,context=ctx),records
def fixture_bytes():
    b=(HERE/'fixed73.json').read_bytes()
    a=json.loads(b)
    need(encode(a)+b'\n'==b and a['policy']==schema(),'schedule')
    return [bytes.fromhex(t) for t in a['pages']]
def bind(first,second):
    raws=[pinned(first,R40),pinned(second,R66)]
    parts=[v[FIRST*68:(FIRST+UNIQUE)*68] for v in raws]
    for j,t in enumerate(parts):fixture(t,j)
    for k in [0,32]:
        need(len(set(t[i+k:i+k+32] for t in parts for pos in range(0,len(t),1088)
            for i in range(pos,pos+1024,64)))==2*UNIQUE,'independent fixture sets')
    data=encode(dict(policy=schema(),pages=[v.hex() for v in parts]))+b'\n'
    q=HERE/'fixed73.json'
    if q.exists():need(data==q.read_bytes(),'precommitted')
    else:
        with q.open('xb') as f:f.write(data)
    need(fixture_bytes()==parts,'binding')
    print(hexof(data),COUNT*2,2*UNIQUE)
if __name__=='__main__':
    need(len(sys.argv)==3,'two synthetic manifests')
    bind(*(Path(f) for f in sys.argv[1:]))
