"""Track the loop-carried values of each 128-bit FP32 accumulator through two trips."""
from pathlib import Path
from collections import Counter
from itertools import product
from struct import pack
from hashlib import sha256
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import tile82 as b,registers82 as t
from tile82 import enc,need,digest,HERE
def tag(case):return 'm'+str(case[0])+case[1]
def shortlist():
    return [[r,v,32,3,'-O3'] for r in (2,4) for v in 'hvx']
def loops(q,x):
    r,tour,u,cap,opt=q['case'];n=q['registers'];y=q['loop']
    need(0<n<=255 and not(q['stack'] or q['loads'] or q['stores'] or q['local']),'resource')
    need(len(x)==y['count'] and len(x)*16==y['end']-y['start']+16,'body')
    ctrl=[v[0] for v in x if len(v)==1]
    need(Counter(ctrl)==Counter({0:y['pads'],1:1,2:1,3:1}) and x[-1]==[3] and
         ctrl.index(1)<ctrl.index(2)<ctrl.index(3),'loop control')
    operations=[v for v in x if len(v)==7]
    need(len(operations)==8*u==y['mma'] and
         sorted({v[0] for v in operations})==y['destinations'],'instruction counts')
    flags=[sum((v[-1]>>k)&1 for v in operations) for k in range(1,6)]
    need(flags==q['uses'],'annotation')
    writes=set();vectors=set()
    for v in x:
        if len(v)==3:writes.add(v[0])
        elif len(v)==7:
            d,a,z,c,m,s,h=v
            need(all(k%4==0 and 0<=k<=n-4 for k in (d,a,z,c)) and m+1<n and s<n,'width')
            vectors.update(range(a,a+4));vectors.update(range(z,z+4));writes.update(range(d,d+4))
        else:need(len(v)==1,'encoded row')
    need(not(vectors&writes) and len(vectors)==24 and max(writes|vectors)<n,'panel clobber')
    state=list(range(n))
    keys=[];entry={};counts=Counter();desc={};pos={};loc={};scales=set()
    for trip in (0,1):
        for j,v in enumerate(x):
            if len(v)==3:
                need(v[0]<n and v[1]<n,'copy')
                state[v[0]]=state[v[1]]
            elif len(v)==7:
                d,a,z,c,m,s,h=v
                key=(a,z)
                if key not in entry:
                    need(trip==0 and state[c:c+4]==list(range(c,c+4)),'entry')
                    entry[key]=c;pos[key]=[];loc[key]=[]
                else:
                    need(state[c:c+4]==[(key,counts[key],l) for l in range(4)],'old accumulator')
                need(type(state[m]) is int and type(state[s]) is int and state[m+1]==state[s],'paired scale')
                if a in desc:need(desc[a]==state[m],'metadata changed')
                desc[a]=state[m];scales.add(state[s])
                counts[key]+=1
                if not trip:
                    loc[key].append(len(keys));pos[key].append(j);keys.append(key)
                state[d:d+4]=[(key,counts[key],l) for l in range(4)]
        need(len(entry)==len(set(entry.values()))==8 and set(counts.values())=={u*(trip+1)},'eight live chains')
        for k,c in entry.items():
            need(state[c:c+4]==[(k,counts[k],l) for l in range(4)],'loop closure')
    aa=set(desc);bb={y for _,y in entry}
    need(len(aa)==len(set(desc.values()))==r and len(bb)==8//r and
         set(entry)==set(product(aa,bb)) and len(scales)==1,'rectangular product')
    initial={u+j for u in entry.values() for j in range(4)}
    need(len(initial)==32 and not(initial & (set(desc.values()) | vectors | scales)),'entry alias')
    need(not (set(desc.values()) & (vectors|scales)) and not(vectors&scales),'descriptor collision')
    def dist(points,p):
        return [v-u for seq in points.values() for u,v in zip(seq,seq[1:]+[p+seq[0]])]
    gap=dist(loc,len(keys));span=dist(pos,len(x))
    need(len(gap)==8*u and sum(gap)==8*len(keys) and sum(span)==8*len(x),'distance')
    visits=[sum(a[j]==b[j] for a,b in zip(keys,keys[1:]+keys[:1])) for j in [0,1]]
    return dict(chains=8,ops=len(keys),renames=sum(v[0]!=v[3] for v in operations),
        adjacent=visits,distance=sorted(Counter(gap).items()),slots=sorted(Counter(span).items()),
        shortest=min(gap),longest=max(gap),under5=sum(q<=4 for q in gap),hints=flags)
def tile(rows):
    c=8//rows
    owners=[None]*8192
    for w in range(8):
        top=(w//(8//c))*rows;left=(w%(8//c))*c
        for j,l,h in product(range(8),range(32),range(4)):
            y=top+j//c;x=left+j%c
            i=(16*y+l//4+(h>>1)*8)*64+8*x+2*(l&3)+(h&1)
            need(0<=i<8192 and owners[i] is None,'output collision')
            owners[i]=(w,j,l,h,32*y+l,32*(x+8)+l,y,8)
    need(all(x is not None for x in owners),'holes')
    tiles=sha256();entry=sha256()
    for q in owners:entry.update(pack('<8H',*q))
    for panel in range(510):tiles.update(pack('<4I',panel*8,panel*1536,panel*9,panel*8192))
    return dict(one_tile=entry.hexdigest(),offsets=tiles.hexdigest(),locations=len(owners)*510)
def check():
    qs=t.catalog();traces=t.read()
    summary=[];chosen={}
    for i,(q,x) in enumerate(zip(qs,traces,strict=True)):
        need(digest(b.source(q['case']).encode('ascii'))==q['unit_sha256'],'source')
        t.decode(q,x)
        w=loops(q,x);summary.append(w)
        if q['case'] in shortlist():
            need(q['registers']==80 and w['ops']==256,'planned loop')
            chosen[tag(q['case'])]=i
    need(len(chosen)==6 and len({q['cubin_sha256'] for q in qs})==len({q['body'] for q in qs})==96,'unique')
    return dict(catalog=t.HASH,stream=digest((HERE/'core82.json.gz').read_bytes()),trace=summary,
        bases=[tile(n) for n in [2,4]],choice=chosen,device=False,arms=len(qs),
        slots=sum(map(len,traces)),chains=8*len(qs))
if __name__=='__main__':
    raw=enc(check())
    if sys.argv[1:]==['--verify']:
        need(raw==(HERE/'flow82.json').read_bytes().strip(),'trace')
        print('Verified 96 bodies and 768 loop-carried chains')
    elif len(sys.argv)==1:print(raw.decode())
    else:raise ValueError('mode')
