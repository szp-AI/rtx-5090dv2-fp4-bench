"""Enumerate all 360 starts, three recurrence patterns, 30 groups and 465 visible intervals."""
from pathlib import Path
from collections import Counter
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from reads128 import need,enc,sha,HERE,BASE,PLUS,old,past,core,marker,offsets,bind,build,decode,cover128,PAGE,size,PAD,B,UNIT
def original(k,width):
    f={112:lambda m,j:j%30,119:old.rotation,123:past.rotation}[k]
    return [tuple((7*f(width,i)+t*30//width)%30 for t in range(width)) for i in range(360)]
def recurrence(seq,stride):
    groups=[[] for _ in range(stride*30)]
    for i,entries in enumerate(seq):
        for h in entries:groups[30*(i%stride)+h].append(i//stride)
    observed=[a for a in groups if a]
    gaps=[b-a for row in observed for a,b in zip(row,row[1:]+[row[0]+360//stride])]
    unseen=len(groups)-len(observed)
    return dict(blind=unseen*30,first=None if unseen else max(b[0] for b in groups)+1,
                wait=None if unseen else max(gaps))
def count(seq,stride):
    boards={}
    for h in set(seq):boards[h]=[sum(1<<((x+b)%30) for x in h) for b in range(30)]
    dist=[];sums=[]
    for i in range(360):
        a,b,c,d,e,f=[boards[seq[(i+k*stride)%360]] for k in range(6)]
        cover=[x|y|z|u|v|w for x,y,z,u,v,w in zip(a,b,c,d,e,f,strict=True)]
        counts=[0]*30
        for j in range(30):
            active=0
            for t in range(j,30):
                active|=cover[t]
                counts[t-j]+=active.bit_count()
        dist.append(counts)
        sums.append(sum(counts))
    return dict(recurrence(seq,stride),lo=min(sums),hi=max(sums),total=sum(sums),first_low=sums.index(min(sums)),
        by_length=list(map(min,zip(*dist))),digest=sha(enc(dist)))
def summaries(seq):return {str(c):count(seq,c) for c in (1,6,12)}
def actual():
    hosts=[2**35+i*2**26 for i in range(6)]
    devices=[2**40+i*2**25 for i in range(6)]
    schedule=build(hosts,devices)
    sequence=[];hashes=[];calls=volume=0
    for i,steps in enumerate(schedule):
        need(offsets(i)==offsets(i+360) and marker(i)==marker(i+360)!=marker(i+6),'period')
        entries=decode(i,hosts[i%6],devices[i%6],steps)
        groups=tuple((s-PAD)//UNIT for j,s,d,n in entries if j==0 and n==UNIT)
        need(groups==offsets(i),'physical offset')
        need(all(tuple((s-PAD)//UNIT for j,s,d,n in entries if j==b and n==UNIT)==tuple((b+x)%30 for x in groups)
            for b in range(30)),'increment')
        hashes.append(sha(enc(entries)))
        calls+=len(entries);volume+=size(i)
        sequence.append(groups)
    need(Counter(map(len,sequence))=={1:180,2:180} and calls==37800 and volume==360*26050560,'bytes')
    distribution=[sum(len(v)==2 for v in sequence[j::12]) for j in range(12)]
    need(distribution==[15]*12 and PAGE==34439168,'proportions')
    return sequence,dict(calls=calls,total_bytes=volume,extra_mean=B//2,mean=volume//360,max_page=PAGE,
       double_per_marker=distribution,digest=sha(enc(hashes)))
def analyze():
    proof=cover128.proof()
    need(all(row in proof['phase4'] for row in PLUS),'slot phase')
    prior={str(z)+'-'+str(m):summaries(original(z,m)) for z in (112,119,123) for m in (1,3,6)}
    a=prior['112-1'];b=prior['123-1']
    need([a[k]['lo'] for k in a]==[11815,11800,11800] and [b[k]['lo'] for k in b]==[12027,7250,8831],'reference')
    seq,layout=actual()
    data=summaries(seq)
    for k,v in data.items():
        need(v['blind']==0 and v['wait']<=b[k]['wait'] and v['lo']>=max(a[k]['lo'],b[k]['lo']),'repeat or coverage')
        need(all(x>=max(y,z) for x,y,z in zip(v['by_length'],a[k]['by_length'],b[k]['by_length'],strict=True)),'by length')
    single=[(z[0],) for z in seq]
    need(recurrence(single,6)['first']==30 and recurrence(single,12)['wait']==30,'anchor properties')
    for c in (6,12):
        for i in range(360):
            hits={x for k in range(6) for x in seq[(i+k*c)%360]}
            need(all(any((x-g)%30<6 for x in hits) for g in range(30)),'six-step guarantee')
    return dict(previous=prior,proof=proof,layout=layout,summary=data,base=BASE,plus=PLUS,
                score_credit=0,measurements=False)
if __name__=='__main__':
    need(sys.argv[1:] in (['--write'],['--verify']),'mode')
    report=analyze()
    f=HERE/'cases128.json'
    if sys.argv[1]=='--write':
        with f.open('xb') as w:w.write(enc(report)+b'\n')
    need(f.read_bytes()==enc(report)+b'\n','reference')
    print([(v['lo'],v['hi'],v['wait']) for v in report['summary'].values()],report['layout']['calls'])
