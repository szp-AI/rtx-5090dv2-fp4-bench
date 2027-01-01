"""Enumerate exact byte intervals and repeatable strip errors. No CUDA or process control."""
import sys
from pathlib import Path
from types import SimpleNamespace as Box
sys.path.insert(0,str(Path(__file__).resolve().parent))
import rotate119 as r
from rotate119 import need,enc,sha,HERE
P=16384
UNIT=557056
BODY=16711680
def fake(fold):
    size=62*P+fold*BODY
    slots=[Box(dst=Box(value=2**37+i*2**28)) for i in range(6)]
    pages=[Box(ctypes=Box(data=2**39+i*2**28),nbytes=size) for i in range(6)]
    return slots,pages
def decode(slot,page,steps,m,rotation):
    need(len(steps)==31 and not steps[30],'last boundary')
    off=0;body=[]
    for j,items in enumerate(steps[:30]):
        strips=[]
        need(len(items)==2+m,'transfers')
        for k,(dst,src,n) in enumerate(items):
            start=src.value-slot.dst.value
            end=dst.value-page.ctypes.data
            need(end==P+off and 0<=start and start+n.value<=BODY+2*P,'containment')
            if k<2:need(start==[0,P+BODY][k] and n.value==P,'guard')
            else:
                z,v=divmod(start-P,UNIT)
                need(not v and 0<=z<30 and n.value==UNIT,'input strip')
                need(z==(j+7*rotation+(k-2)*(30//m))%30,'strip identity')
                strips.append(z)
            off+=n.value
        need(len(set(strips))==m,'distinct strips')
        body.append(strips)
    need(off==page.nbytes-2*P==60*P+m*BODY,'output bytes')
    return body
def transfer(m):
    slots,pages=fake(m)
    choices=r.build(slots,pages,m)
    need(len(choices)==180,'allocation')
    results={}
    for (s,t),steps in choices.items():
        z=decode(slots[s],pages[s],steps,m,t)
        results[s,t]=z
    digest=sha(enc([[s,k,results[s,k]] for s in range(6) for k in range(30)]))
    return dict(bindings=len(choices),bytes=60*P+BODY*m,copies=30*(2+m),reads=180*30*(2+m),
        guards=180*60,body=180*30*m,digest=digest),results
def modes(m):
    base=[i%30 for i in range(1800)]
    step={1:7,3:1,6:0}[m]
    offset=[(i+step*(i//30))%30 for i in range(1800)]
    schedule=[r.rotation(m,i) for i in range(1800)]
    return dict(fixed=base,block=offset,balanced=schedule)
def gap(seq,period,c,d):
    # An error in step j and strip g is touched exactly when g-j shares the same class as 7*t.
    # Multiplication by 7 permutes each of these class spaces.
    book=[[] for k in range(c*d)]
    for i,t in enumerate(seq):book[(i%c)*d+t%d].append(i)
    empty=sum(not x for x in book)
    spans=[(b-a)//c for x in book if x for a,b in zip(x,x[1:]+[period+x[0]])]
    counts=[len(x) for x in book]
    return dict(min_hits=min(counts),max_hits=max(counts),
        missing=empty*(30//d)*30,lo=min(spans),hi=max(spans))
def windows(seq,d):
    f=seq+seq[:5]
    counts=[len({t%d for t in f[i:i+6]})*(30//d) for i in range(len(seq))]
    return min(counts),max(counts)
def agenda(seq,m):
    d=30//m
    n=len(seq)
    phases=[gap(seq,n,c,d) for c in (1,6,12)]
    return dict(jobs=n,strip=phases,ordinal=[gap(seq,n,c,30) for c in (1,6,12)],
        six=list(windows(seq,d)),
        first180=sum(30*(30-len({(j+7*seq[i]+k*d)%30 for i in range(s,180,6) for k in range(m)}))
            for s in range(6) for j in [0]))
def explicit(m,seq,data,n,channels):
    found=set()
    for i,t in enumerate(seq[:n]):
        for j,groups in enumerate(data[i%6,t]):
            for g in groups:found.add((i%channels,j,g))
    return channels*30*30-len(found)
def analyze():
    cases={}
    for m in (0,1,3,6):
        addr,data=transfer(m)
        entry=dict(plan=addr)
        if m:
            sequences=modes(m)
            entry['cases']={key:agenda(seq,m) for key,seq in sequences.items()}
            for label,s in sequences.items():
                z=entry['cases'][label]
                need(z['first180']==explicit(m,s,data,180,6),'first 180')
                need(z['six']==[min(30,6*m)]*2,'short windows')
                for j,channels in enumerate([1,6,12]):
                    need(z['strip'][j]['missing']==explicit(m,s,data,len(s),channels),'address exposure')
            balanced=sequences['balanced']
            need(balanced==balanced[:360]*5,'rotation period')
            need(explicit(m,balanced,data,180,6)==explicit(m,balanced,data,360,12)==0,'coverage')
            for i in range(360):
                s,t=r.coordinates(m,i)
                need(s==i%6 and r.bridge.marker(i)==(150 if i%12<6 else 105),'slot and token')
            need(len({(i%12,balanced[i]) for i in range(360)})==360,'every order')
            entry['cycle']=balanced[:360]
        cases[str(m)]=entry
    return dict(phase={str(k):v for k,v in r.Q.items()},folds=cases,device=False,performance=None)
def generate():
    z=analyze()
    need(sys.argv[1:] in (['--write'],['--check']),'action')
    f=HERE/'map119.json'
    b=enc(z)+b'\n'
    if sys.argv[1]=='--write':
        with f.open('xb') as v:v.write(b)
    need(f.read_bytes()==b,'agreement')
    for m,x in z['folds'].items():
        if m!='0':
            print('tap'+m,[(key,[v['missing'] for v in y['strip']],[v['hi'] for v in y['strip']]) for key,y in x['cases'].items()])
    print('Actual pointer plans on synthetic bases',sum(v['plan']['reads'] for v in z['folds'].values()),sha(b))
if __name__=='__main__':generate()
