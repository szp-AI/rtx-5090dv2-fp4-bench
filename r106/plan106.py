"""Select one vector and one scalar implementation after all balanced measurements."""
from pathlib import Path
import sys,json,hashlib
from collections import Counter
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r105').is_dir() else HERE.parent/'release'
R105='be76af7c93e6e4bba76a3cd30b518bdadbaee3e691b4099ab8a06f0902937de2'
R101='cb8fbf1e0ee78cc6a218abcfdaa533d4f1072dcae44145c6829d819aab5db28e'
PROOF='071d840e49bbad78adf71da95d755165f55ab4e6294bb25905796d064472e1ee'
def seal(n,h):
    def read(k,want):
        f=ROOT/n/k
        if Path(k).name!=k or not f.is_file() or f.is_symlink():raise ValueError('input')
        b=f.read_bytes()
        if hashlib.sha256(b).hexdigest()!=want:raise ValueError('pin '+k)
        return b
    for s in read('SHA256SUMS',h).decode().splitlines():
        h,k=s.split('  ');read(k,h)
seal('r105',R105);seal('r101',R101)
sys.path[:0]=[str(HERE),str(ROOT/'r105'),str(ROOT/'r101')]
import plan105 as val,verify105,proof105,design104 as layout104
from plan105 import BASE,scales,enc,need,digest,WORDS
from plan96 import TIMES,d,columns,MODES,score87,probe92
import effects101
VECTORS=['c1','c16','c24','c31','c32','c64']
SCALARS=['d1','d32']
TAGS=BASE+VECTORS+SCALARS
NOMINEES=[VECTORS,SCALARS]
PANELS=[BASE+VECTORS,BASE+SCALARS+['c1','c24','c31','c32']]
KEYS={t:t if t in BASE else layout104.function(t) for t in TAGS}
ARGS=layout104.schedule()|{'xv32O3':[[32768]]}
FIRST=30
DRAW=FIRST+6*128
PROFILE=DRAW+864
END=PROFILE+192
def code():
    return {k:digest((HERE/k).read_bytes()) for k in ('plan106.py','effects106.py','study106.py','run106.py')}
def fixed(i,panel):
    order=scales.p.balanced(i if panel==0 else 5-i)
    tags=PANELS[panel]
    out=[tags[scales.p.TAGS.index(t)] for t in order]
    need(len(out)==64 and Counter(out)=={k:8 for k in tags},'order')
    return out
def layout():
    for i in range(3):
        for slot,t in enumerate(TAGS):yield ('warm' if i else 'layout',i,slot,t)
def panels(i):
    return [i%2,1-i%2]
def calibrated():
    for i in range(6):
        for j,panel in enumerate(panels(i)):
            for k,t in enumerate(fixed(i,panel)):yield ('plain',3+i,j*64+k,t)
def probes(i):
    for turn in range(24):
        for x in range(6):
            step=1 if (i+turn)%2 else 5
            yield 6*turn+x,(i+turn+x*step)%6
def profiles():
    out=[]
    for i in range(6):
        for panel in panels(i):
            a=fixed(i,panel)[:8]
            out.append(dict(index=i+3,mode='EATRW',tags=a+a[::-1],panel=panel))
    return out
def extract(plain,i,panel):
    s=128*i+64*panels(i).index(panel)
    return plain[s:s+64]
def select(plain):
    need(len(plain)==768,'calibration')
    for r,v in zip(plain,calibrated(),strict=True):
        need(tuple(r[k] for k in ('phase','index','slot','tag'))==v,'calibration order')
        need(all(type(r[t]) is int and 0<r[t]<1400*10**6 for t in TIMES),'elapsed')
    out=[]
    for i,options in enumerate(NOMINEES):
        block=[r for k in range(6) for r in extract(plain,k,i)]
        # A worst-clock total is an integer. Ties keep the prespecified order.
        def score(tag):return max(sum(v[t] for v in block if v['tag']==tag) for t in TIMES)
        out.append(min(options,key=score))
    return out
def pairs(selected):
    need(len(selected)==2 and all(t in choices for t,choices in zip(selected,NOMINEES)),'selected')
    return [[b,t] for t in selected for b in BASE+[t[0]+('32' if t[1:]=='1' else '1')]]
def probe_order(selected,bits):
    match=pairs(selected)
    need(len(bits)==864 and all(type(t) is int and t in (0,1) for t in bits),'draw count')
    for i in range(6):
        for k,j in probes(i):yield ('draw',i+3,k,match[j][bits[144*i+k]])
def order(selected,bits):
    yield from layout()
    yield from calibrated()
    yield from probe_order(selected,bits)
    for group in profiles():
        for j,t in enumerate(group['tags']):yield ('profiled',group['index'],j,t)
def sequence(index,tag):
    if index:return ARGS[tag]
    return [[1]] if tag in BASE else [[1,0]]
def schema():
    q=val.schema()
    need(digest(enc(q))==PROOF,'proof')
    base=scales.p.schema()
    need(digest(enc(base))==scales.R96_PLAN,'controls')
    need(set(ARGS)==set(TAGS) and set(KEYS.values())==set(q['arms']),'images')
    for i in range(6):
        a=list(probes(i))
        for slot in range(6):need(Counter(x[1] for x in a[slot::6])==dict.fromkeys(range(6),4),'slots')
        need(all(sorted(x[1] for x in a[k:k+6])==list(range(6)) for k in range(0,144,6)),'pairs')
    return dict(r105=R105,r101=R101,proof=PROOF,r96=scales.R96_PLAN,arms=q['arms'],tags=TAGS,
        keys=KEYS,args=ARGS,outputs=base['outputs'],controls=BASE,nominees=NOMINEES,panels=PANELS,
        selection='one per panel, minimum of largest clock totals, first tie',
        order=profiles(),draws=[list(probes(i)) for i in range(6)],plain=list(calibrated()),
        clocks=TIMES,metrics=columns('EATRW'),ops=d.OPS,instructions=d.INST,words=WORDS,
        rule=dict(base['rule'],contrasts=18,threshold_family=108,primary_controls=2),
        continuous=False)
def manifest():
    spec=schema()
    m=[]
    for t in VECTORS:
        for s in SCALARS:
            arms=pairs([t,s])
            left=sum(min(len(ARGS[a]),len(ARGS[b])) for a,b in arms)
            right=sum(max(len(ARGS[a]),len(ARGS[b])) for a,b in arms)
            m.append([144*left,144*right])
    rows=list(order(['c32','d1'],[0]*864))
    fixed=sum(len(sequence(i,t)) for k,i,j,t in rows if k!='draw')
    need(len(rows)==END==1854 and Counter(x[0] for x in rows)==dict(layout=10,warm=20,plain=768,draw=864,profiled=192),'schedule')
    need(not probe92.sufficient(94) and probe92.sufficient(95),'threshold')
    return dict(plan=digest(enc(spec)),jobs=END,words=END*WORDS,draws=864,
        profiled=192,tensor_verified_if_complete=192*d.INST,
        launches_bounds=[fixed+min(x[0] for x in m),fixed+max(x[1] for x in m)],continuous=None)
if __name__=='__main__':print(manifest())