"""Preflight and numbered synthetic data for the deferred-return duration experiment."""
from pathlib import Path
from hashlib import sha256
import sys,json,math
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r70').is_dir() else HERE.parent/'release'
def need(ok,label):
    if not ok:raise ValueError(label)
def hexof(v):return sha256(v).hexdigest()
def pin(f,h):
    q=f.read_bytes()
    need(f.is_file() and not f.is_symlink() and hexof(q)==h,'mismatch '+f.name)
    return q
def enc(v):return json.dumps(v,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')
R70='4d45cef2dec51cd5bf811e6fd7935cdfb5ac25a8dd1bb816e2fc778bce299028'
def seal(name,h):
    root=ROOT/name
    data=pin(root/'SHA256SUMS',h)
    names=set()
    for q in data.decode('ascii').splitlines():
        digest,k=q.split('  ')
        need(Path(k).name==k and k not in names,'path')
        pin(root/k,digest);names.add(k)
    need(names=={p.name for p in root.iterdir() if p.is_file()}-{'SHA256SUMS'},'file set')
seal('r70',R70)
sys.path.insert(0,str(ROOT/'r70'))
import scheme70 as s
plan0,key,arm=s.imports()
from scheme70 import OPS,W,N,D,FLIGHT
import frames
plan1=json.loads(pin(ROOT/'r66/plan0.json','c585d433925eaec9f9ebceab7ff2794aa3464a754e402427f5d0cf83c51f1f70'))
need(plan0.keys()==plan1.keys() and {k for k in plan0 if plan0[k]!=plan1[k]}=={'id','seed','nonce'},'plans')
PLANS=[plan0,plan1]
HASHES=[s.MANIFEST,'f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344']
NS=10**9
SECONDS=1800
TARGET=3352
PERIODS=dict(rehearsal=[[0,1920,1952],[1,57920,57952]],
    pilot=[[0,2048,3072],[1,58000,59024]],duration=[[0,4096,81920],[1,60000,81920]])
def positions(mode):
    need(mode in PERIODS,'mode')
    return [(side,job) for side,l,r in PERIODS[mode] for job in range(l,r)]
def identity():
    return {q:hexof((HERE/q).read_bytes()) for q in ['plan74.py','run74.py','review74.py','paired74.py']}
def choose():
    # A separate replicated screen makes the choice. The control names and decision are rechecked offline.
    x=json.loads((HERE/'decision74.json').read_bytes())
    need(x['candidate'] in ('late','both') and x['source']=='r73' and
         set(x)=={'candidate','source','index','analysis'},'selection')
    seal('r73',x['index'])
    outcome=json.loads(pin(ROOT/'r73/analysis73.json',x['analysis']))['summary']
    need(outcome['chosen']==x['candidate'] and outcome['control_ok'] and outcome['timing_ok'] and
        x['candidate'] in outcome['eligible'] and outcome['duration'] is None,'replication')
    return x
def rule(selection):
    target=(1000*TARGET*NS*SECONDS+OPS-1)//OPS
    need(target==86079 and N==16,'thirty minute requirement')
    m=positions('duration')
    need(len(m)==99744 and len(set(m))==len(m) and len(m)>target,'capacity')
    others=set(positions('rehearsal')+positions('pilot'))
    need(len(others)==2112 and others.isdisjoint(m) and
         all(not 81920<=v<82448 and v>=400 and (not side or v>=57568) for side,v in others|set(m)),'holdout')
    return dict(scope='fully checked, including worker start and close',choice=selection,slots=D,
        outstanding=FLIGHT,words=W,ops=OPS,group=N,reference=HASHES,sources=identity(),periods=PERIODS,
        seconds=SECONDS,target_TOPS=TARGET,kernel=arm['image'],r70=R70,
        min_jobs_exact=target,min_grouped_exact=((target+N-1)//N)*N,stop='first group boundary at or beyond duration',
        monitoring='relative times, paired queries, independent guard and event checks',max_gap_ns=NS,
        windows_ms=[1000,10000,60000,300000,900000,1800000],overshoot_ceiling_ns=3*NS)
def manifests(paths):
    need(len(paths)==2,'two inputs')
    return [pin(Path(k),h) for k,h in zip(paths,HASHES,strict=True)]
def receipts(raw,mode,expected=True):
    need([hexof(b) for b in raw]==HASHES,'manifest data')
    indices=positions(mode)
    books=[dict(pages={},roots={},pairs={},context=frames.plan_context(q)) for q in PLANS]
    wires=set();golds=set();chunks=[]
    for a in range(0,len(indices),N):
        side,first=indices[a]
        need(first%N==0 and indices[a:a+N]==[(side,first+j) for j in range(N)],'group alignment')
        book=books[side]
        block=raw[side][first*68:(first+N)*68]
        need(len(block)==1088,'page')
        k=first//N
        pairs=[];stream=bytearray()
        for j in range(N):
            item=block[j*64:j*64+64]
            wire,gold=item[:32],item[32:]
            book['pairs'][first+j]=item
            pairs.append((first+j,wire,gold));stream.extend(item+gold)
            wires.add(wire);golds.add(gold)
        tail=frames.batch(book['context'],k,pairs)
        need(tail==block[-32:],'frame')
        whole=block[-64:-32];book['roots'][k]=whole;book['pages'][k]=hexof(block)
        stream.extend(whole*2+tail*2)
        need(len(stream)==N*104,'verification record')
        if expected:chunks.append(bytes(stream))
    need(len(wires)==len(golds)==len(indices),'repeated values')
    return books,chunks
def commit(name,b):
    f=HERE/name
    if f.exists():need(f.read_bytes()==b,'pre-existing '+name)
    else:
        with f.open('xb') as stream:stream.write(b)
    return hexof(b)
def check_limits():
    jobs=positions('duration')
    n=(1000*TARGET*NS*SECONDS+OPS-1)//OPS
    need(n*OPS>=1000*TARGET*NS*SECONDS>(n-1)*OPS,'ceiling')
    print('Minimum at 1800 s',n,N*((n+N-1)//N),'available',len(jobs))
if __name__=='__main__':
    check_limits()
    need(len(sys.argv)==3,'two precommitted reference files')
    raw=manifests(sys.argv[1:])
    scan=[receipts(raw,k)[1] for k in PERIODS]
    print('Distinct inputs', [len(q)*N for q in scan])
    print('Plan',commit('policy74.json',enc(rule(choose()))+b'\n'))
