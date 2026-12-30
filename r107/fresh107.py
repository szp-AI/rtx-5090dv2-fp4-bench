"""Two complete independent synthetic shot lists. Each group has its own context."""
from pathlib import Path
from hashlib import sha256
from functools import lru_cache
import json,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r74').is_dir() else HERE.parent/'release'
R88='606a2d86419d0a30280678563ceb0ad2d1fb3661029abb9fca881e0907873e35'
def need(v,label):
    if not v:raise ValueError(label)
def sha(v):return sha256(v).hexdigest()
def enc(v):return json.dumps(v,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')
def pin(path,h):
    need(path.is_file() and not path.is_symlink(),'file')
    raw=path.read_bytes()
    need(sha(raw)==h,'changed '+path.name)
    return raw
def seal(n,h):
    folder=ROOT/('r'+str(n));seen=set()
    for line in pin(folder/'SHA256SUMS',h).decode('ascii').splitlines():
        tag,name=line.split('  ')
        need(name not in seen and name==Path(name).name,'catalog')
        pin(folder/name,tag);seen.add(name)
    need(seen,'empty')
seal(88,R88)
sys.path.insert(0,str(ROOT/'r88'))
import bind88 as audit
from bind88 import p as old
from plan74 import N,D,FLIGHT,NS,SECONDS,OPS,W,TARGET,frames
L=86080
BLOCK=N*68
PERIODS={'rehearsal':(0,32),'pilot':(32,1056),'duration':(1056,L)}
need(N==16 and L%N==0 and BLOCK==1088 and D==6 and FLIGHT==3,'queue')
def positions(mode):
    lo,hi=PERIODS[mode]
    return [(side,j) for i in range(lo,hi,N) for side in (0,1) for j in range(i,i+N)]
def validate_plan(plan):
    base=old.PLANS[0]
    need(type(plan) is dict and set(plan)==set(base),'plan keys')
    need({k for k in plan if enc(plan[k])!=enc(base[k])}=={'id','seed','nonce'},'plan fields')
    need(type(plan['seed']) is int and 0<=plan['seed']<2**31 and
        type(plan['nonce']) is int and 0<=plan['nonce']<2**26,'seed')
    key=plan['id']
    need(type(key) is str and len(key)==64 and bytes.fromhex(key).hex()==key,'id')
    return frames.plan_context(plan)
def pairs(buf,first):
    need(type(first) is int and 0<=first<L and first%N==0 and len(buf)==L*68,'manifest geometry')
    part=buf[first*68:(first+N)*68]
    return part,[(first+k,part[k*64:k*64+32],part[k*64+32:k*64+64]) for k in range(N)]
def parse(plan,buf):
    ctx=validate_plan(plan)
    need(len(buf)==L*68,'deck size')
    for first in range(0,L,N):
        part,line=pairs(buf,first)
        need(frames.batch(ctx,first//N,line)==part[-32:],'order')
        yield from ((a,b) for _,a,b in line)
def catalog(plans,raw,previous):
    need(len(plans)==len(raw)==len(previous)==2,'number of decks')
    for k in ('id','seed','nonce'):
        need(len({plan[k] for plan in old.PLANS+plans})==4,'reused '+k)
    need([sha(b) for b in previous]==old.HASHES,'previous')
    seen=[set(),set()]
    all_books=previous+raw
    for i,(q,buf) in enumerate(zip(old.PLANS+plans,all_books,strict=True)):
        for a,b in (parse(q,buf) if i>=2 else old_pairs(buf)):
            for z,s in zip((a,b),seen,strict=True):
                need(z not in s,'duplicate')
                s.add(z)
        need(all(len(s)==(i+1)*L for s in seen),'volume')
    out=[dict(plan=q,context=validate_plan(q).hex(),manifest=sha(b),length=len(b))
        for q,b in zip(plans,raw,strict=True)]
    ordered=[x for k in PERIODS for x in positions(k)]
    need(len(ordered)==2*L==len(set(ordered)),'partition')
    return dict(decks=out,comparison=old.HASHES,distinct_input=len(seen[0]),distinct_output=len(seen[1]),
        full_shots=2*L,stages={k:len(positions(k)) for k in PERIODS},physical_panels=2*L*510,device=False)
def old_pairs(b):
    need(len(b)==L*68,'old manifest size')
    for i in range(0,L,N):
        _,r=pairs(b,i)
        yield from ((x,y) for _,x,y in r)
def load_decks(paths):
    index=json.loads((HERE/'decks107.json').read_bytes())
    plans=[item['plan'] for item in index['decks']]
    need(len(paths)==len(plans)==2,'manifest paths')
    data=[pin(Path(path),item['manifest']) for path,item in zip(paths,index['decks'],strict=True)]
    return plans,data
def assemble(plans,data,mode):
    jobs=positions(mode)
    need(len(plans)==len(data)==2,'sources')
    books=[dict(pages={},roots={},pairs={},context=validate_plan(q)) for q in plans]
    records=[]
    for i in range(0,len(jobs),N):
        d,first=jobs[i]
        need(d==(i//N)%2 and jobs[i:i+N]==[(d,first+j) for j in range(N)],'order')
        book=books[d];a=first//N
        block,line=pairs(data[d],first)
        tail=frames.batch(book['context'],a,line)
        need(tail==block[-32:] and a not in book['pages'],'frame')
        full=block[-64:-32]
        record=bytearray()
        for idx,x,y in line:
            book['pairs'][idx]=x+y
            record.extend(x+y+y)
        record.extend(full+full+tail+tail)
        need(audit.packet(plans[d],first,[(x,y) for _,x,y in line],full)==bytes(record),'second framing')
        records.append(bytes(record))
        book['pages'][a]=sha(block);book['roots'][a]=full
    need(len(records)*N==len(jobs) and all(len(x)==1664 for x in records),'stream')
    return jobs,books,records
def summary(plans,raw):
    doc={}
    for mode in PERIODS:
        jobs,_,receipts=assemble(plans,raw,mode)
        doc[mode]=dict(jobs=len(jobs),groups=len(receipts),first=list(jobs[0]),last=list(jobs[-1]),
            total=sha(b''.join(receipts)),pages=sha(b''.join(sha256(x).digest() for x in receipts)))
    return doc
if __name__=='__main__':
    need(len(sys.argv)==6 and sys.argv[1] in ('--write','--verify'),'mode, two new folders and two old files')
    paths=list(map(Path,sys.argv[2:]))
    plans=[json.loads((f/'plan.json').read_bytes()) for f in paths[:2]]
    raw=[(f/'expected.bin').read_bytes() for f in paths[:2]]
    obj=catalog(plans,raw,old.manifests(paths[2:]))
    obj['streams']=summary(plans,raw)
    path=HERE/'decks107.json'
    if sys.argv[1]=='--write':
        with path.open('xb') as f:f.write(enc(obj)+b'\n')
    need(path.read_bytes()==enc(obj)+b'\n','reference catalog')
    print('Synthetic input verification',obj['stages'],obj['distinct_input'],obj['distinct_output'],sha(path.read_bytes()))
