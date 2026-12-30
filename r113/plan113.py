"""Prespecified comparison of in-stream checks between the 31 partial sums."""
from pathlib import Path
import sys,json,math,hashlib
from collections import Counter
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r112').is_dir() else HERE.parent/'release'
LOCK='17ca4e0cc840baaf00e33891dc7e24463c1488f9f589e503bb14a22f3b8ec883'
def frozen():
    folder=ROOT/'r112'
    def get(name,h):
        path=folder/name
        if path.name!=name or path.is_symlink():raise ValueError('file')
        b=path.read_bytes()
        if hashlib.sha256(b).hexdigest()!=h:raise ValueError('reference')
        return b
    for line in get('SHA256SUMS',LOCK).decode('ascii').splitlines():
        h,k=line.split('  ');get(k,h)
frozen()
sys.path[:0]=[str(HERE),str(ROOT/'r112')]
import taps112 as taps
from taps112 import r
from plan106 import d,enc,need,digest,TIMES,MODES,columns,val,WORDS,scales
BASE=r.BASE+['c1','c31']
FOLD={'tap'+str(n):n for n in taps.FOLDS}
NEW=list(FOLD)
TAGS=BASE+NEW
KEYS={t:r.KEYS[t if t in BASE else 'c31'] for t in TAGS}
ARGS={t:r.ARGS[t if t in BASE else 'c31'] for t in TAGS}
BOOK=json.loads((ROOT/'r112/prefix112.json').read_bytes())['results']
FIRST=24
DRAW=FIRST+6*64
PROFILE=DRAW+4*144
END=PROFILE+6*16
def code():
    return {f:digest((HERE/f).read_bytes()) for f in
      ['plan113.py','assess113.py','study113.py','return113.py','run113.py']}
def layout():
    for i in range(3):
        for slot,t in enumerate(TAGS):yield ('layout' if not i else 'warm',i,slot,t)
def fixed(i):
    order=r.scales.p.balanced(i)
    out=[TAGS[r.scales.p.TAGS.index(t)] for t in order]
    need(len(out)==64 and Counter(out)==dict.fromkeys(TAGS,8),'balance')
    return out
def calibrated():
    for i in range(6):
        for k,t in enumerate(fixed(i)):yield ('plain',3+i,k,t)
def profiles():
    out=[]
    for i in range(6):
        block=fixed(i)[:8]
        out.append(dict(index=i+3,mode='EATRW',tags=block+block[::-1]))
    return out
def select(plain):
    need(len(plain)==384,'complete selection')
    def score(t):
        found=[x for x in plain if x['tag']==t]
        need(len(found)==48,'same count')
        return max(sum(x[k] for x in found) for k in TIMES)
    return min(NEW,key=score)
def pairs(target):
    need(target in NEW,'nomination')
    return [[k,target] for k in BASE]
def probes(i):
    for run in range(24):
        h=-1 if (run+i)%2 else 1
        for k in range(4):yield run*4+k,(run+i+k*h)%4
def probe_order(target,bits):
    match=pairs(target)
    need(len(bits)==576 and all(type(x) is int and x in (0,1) for x in bits),'assignments')
    for i in range(6):
        for k,j in probes(i):yield ('draw',i+3,k,match[j][bits[96*i+k]])
def order(target,bits):
    yield from layout()
    yield from calibrated()
    yield from probe_order(target,bits)
    for group in profiles():
        for j,t in enumerate(group['tags']):yield ('profiled',group['index'],j,t)
def sequence(index,t):
    return ARGS[t] if index else r.sequence(index,t if t in BASE else 'c31')
def expected(index,t):
    need(type(index) is int and 0<=index<=8 and t in TAGS,'input label')
    if not index or t in BASE:return [0,0,None]
    m=FOLD[t]
    q=BOOK[index-1]
    need(q['index']==index and q['rotation']==(index-3)%30,'rotation')
    return [30*(m+2),taps.size(m),q['returned'][str(m)]]
def schema():
    prior=r.schema()
    need(json.loads((ROOT/'r112/layout112.json').read_bytes())==taps.project(),'source')
    need(len(BOOK)==8 and [x['prefix'][-1] for x in BOOK]==prior['outputs'][1:],'output anchoring')
    for i in range(6):
        turn=list(probes(i))
        need(len(turn)==96 and all([j for _,j in turn[z::4]].count(w)==6 for z in range(4) for w in range(4)),'slots')
        need(all(sorted(j for _,j in turn[k:k+4])==[0,1,2,3] for k in range(0,96,4)),'strata')
    tail=sum(math.comb(144,i) for i in range(95,145))
    need(12000*tail<2**144<12000*(tail+math.comb(144,94)),'family')
    return dict(r112=LOCK,r106=digest(enc(prior)),arms=prior['arms'],controls=BASE,nominees=NEW,
        folds=FOLD,tags=TAGS,keys=KEYS,args=ARGS,outputs=prior['outputs'],order=profiles(),
        selection='minimum worst total, listed order',draws=[list(probes(i)) for i in range(6)],
        plain=list(calibrated()),clocks=TIMES,metrics=columns('EATRW'),ops=d.OPS,
        instructions=d.INST,words=WORDS,rule=dict(prior['rule'],contrasts=12,threshold_family=120,primary_controls=4),
        continuous=False)
def manifest():
    q=schema()
    bounds={}
    for name in NEW:
        items=[]
        for bit in (0,1):
            rows=list(order(name,[bit]*576))
            need(len(rows)==END==1080,'jobs')
            items.append([sum(len(sequence(i,t)) for _,i,j,t in rows),
                sum(expected(i,t)[0] for _,i,j,t in rows),sum(expected(i,t)[1] for _,i,j,t in rows)])
        bounds[name]=items
    return dict(plan=digest(enc(q)),short=8,full=1072,results=END,words=END*WORDS,
        instructions_profiled=96*d.INST,limits=bounds,device=False)
if __name__=='__main__':print(enc(manifest()).decode())
