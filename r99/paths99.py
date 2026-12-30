"""Follow all accumulator lanes through two loop boundaries, additions, stores."""
from pathlib import Path
from collections import Counter
from itertools import product
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from split99 import need,sha,enc,HERE,OPS,WORDS,MMA,STEPS,cases,source
from pack99 import decode

def check(q,flow):
    r,c,s,tour,m,opt=q['case'];f=r*c;size=f*s;unroll=m//size
    core,tail=flow;lim=q['registers'];a=q['loop']
    need(type(lim) is int and 0<lim<=255 and all(type(t) is int and t>=0 for x in core+tail for t in x),'register values')
    need(sha(enc([decode(q,x) for x in core]))==q['body'],'body digest')
    codes=[x[0] for x in core if len(x)==1]
    need(m==a['mma'] and a['count']==len(core)==1+(a['end']-a['start'])//16 and
         sum(len(x)==7 for x in core)==m and codes.count(0)==a['pads'] and
         [k for k in codes if k]==[1,2,3] and core[-1]==[3],'controls')
    need(65536%(s*unroll)==0 and m*(65536//(s*unroll))*(32640//f)==MMA,'work')
    need(a['destinations']==sorted(set(x[0] for x in core if len(x)==7)),'destinations')
    need(not any(q[k] for k in ['loads','stores','stack','local']),'spill')
    vec=set();writes=set()
    for v in core:
        if len(v)==3:
            need(max(v[:2])<lim,'move')
            writes.add(v[0])
        if len(v)==7:
            d,left,right,z,b,e,mask=v
            need(all(x%4==0 and x+4<=lim for x in (d,left,right,z)) and b+1<lim and e<lim,'vector')
            for start in [left,right]:vec.update(range(start,start+4))
            writes.update(range(d,d+4))
    need(len(vec)==4*(r+c) and not(vec&writes),'invariant vectors')
    state=list(range(lim))
    pair={};count=Counter();loc={};seen=[];meta={};scales=set()
    for turn in range(2):
        for pos,v in enumerate(core):
            if len(v)==3:state[v[0]]=state[v[1]]
            if len(v)!=7:continue
            d,left,right,z,b,e,mask=v
            need(type(state[b]) is int and state[b+1]==state[e] and type(state[e]) is int,'scales')
            if left in meta:need(meta[left]==state[b],'metadata changed')
            meta[left]=state[b];scales.add(state[e])
            curr=state[z:z+4]
            key=left,right
            if type(curr[0]) is int:
                entry=curr[0]
                need(not turn and curr==list(range(entry,entry+4)) and entry not in pair,'new partial')
                pair[entry]=key;loc[entry]=[]
            else:
                entry=curr[0][0]
                need(pair[entry]==key and curr==[(entry,count[entry],j) for j in range(4)],'continuity')
            if not turn:
                loc[entry].append((len(seen),pos));seen.append(key)
            count[entry]+=1
            state[d:d+4]=[(entry,count[entry],j) for j in range(4)]
        need(len(pair)==size and set(count.values())=={unroll*(turn+1)},'independent chains')
        for b in pair:need(state[b:b+4]==[(b,count[b],j) for j in range(4)],'closure')
    links=Counter(pair.values())
    right={x[1] for x in links};left=set(meta)
    need(len(left)==r and len(right)==c and not(left&right) and links=={i:s for i in product(left,right)},'partial grouping')
    need(len(scales)==1 and len(set(meta.values()))==r,'selector mapping')
    entries={b+j for b in pair for j in range(4)}
    need(len(entries|vec|scales|set(meta.values()))==4*size+4*(r+c)+1+r,'role overlap')
    def symbol(x):
        if type(x) is int:return None
        e,v,j=x
        return (pair[e],j,frozenset([e])) if v==count[e] else None
    def read(p):
        x=regs[p]
        need(x is not None,'unavailable partial')
        return x
    # The epilogue can use the last renamed value or a still-live copy.
    regs=list(map(symbol,state));stored=set();adds=0
    for row in tail:
        if not row:continue
        op,*v=row
        need(op in range(4) and len(v)==[2,2,3,1][op] and v[0]<lim,'epilogue')
        if op==0:
            d,n=v;need(n in (1,2) and d+n<=lim,'clobber')
            regs[d:d+n]=[None]*n
        elif op==1:
            d,x=v;need(x<lim,'copy');regs[d]=regs[x]
        elif op==2:
            d,x,y=v;need(x<lim and y<lim,'merge registers')
            A,B=read(x),read(y)
            need(A[:2]==B[:2] and not (A[2]&B[2]),'unlike or repeated addends')
            regs[d]=(*A[:2],A[2]|B[2]);adds+=1
        else:
            result=read(v[0])
            need(len(result[2])==s and result[:2] not in stored,'missing or duplicate store')
            stored.add(result[:2])
    need(adds==q['fadds']==4*f*(s-1) and len(stored)==4*f,'epilogue totals')
    gaps=[];slots=[]
    for xy in loc.values():
        for (x,y),(u,v) in zip(xy,xy[1:]+[(xy[0][0]+m,xy[0][1]+len(core))]):
            gaps.append(u-x);slots.append(v-y)
    need(sum(gaps)==m*size and sum(slots)==len(core)*size,'wrap')
    pairs=list(zip(seen,seen[1:]+seen[:1]))
    near=[sum(x[j]==y[j] for x,y in pairs) for j in (0,1)]
    hints=[sum((v[6]>>j)&1 for v in core if len(v)==7) for j in range(1,6)]
    return dict(parts=s,fragments=f,chains=size,gaps=sorted(map(list,Counter(gaps).items())),
      shortest=min(gaps),longest=max(gaps),span=[min(slots),max(slots)],reuse=near,
      both=sum(x==y for x,y in pairs),hints=hints,
      merged=adds,loop_mma=m,loop_other=len(core)-m,moves=sum(len(x)==3 for x in core),
      renamed=sum(v[0]!=v[3] for v in core if len(v)==7),short=q['static_mma']-m)

def readset(label):
    need(label in ('base','tagged'),'family')
    q=json.loads((HERE/(label+'99.json')).read_bytes())
    t=json.loads(gzip.decompress((HERE/(label+'-flow99.json.gz')).read_bytes()))
    need(len(q)==len(t)==324 and [a['case'] for a in q]==cases(),'catalog')
    return q,t
