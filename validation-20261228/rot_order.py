"""Six held-out inputs, two directions, all orders of three labels.
No device or file access beyond local source files and the frozen design.
"""
from pathlib import Path
import hashlib,sys,json
from collections import Counter,defaultdict
from itertools import permutations,product,combinations_with_replacement
HERE=Path(__file__).resolve().parent
ROOT=HERE if (HERE/'six_match.py').is_file()else HERE.parent/'public'
sys.path.insert(0,str(ROOT))
from stream_protocol import need,sha,encode,WORDS,OPS
MODE=('six','mosaic')
ROLES=('q0','q0_repeat','pick')
WORDS3=tuple(''.join(x) for x in permutations('ABC'))
VERSION='rotation-6-2-1'
def possible(mode):
    need(mode in MODE,'suite')
    return sorted(x+str(w)for x in ('hp' if mode=='six'else 'cmpu')for w in (64,128,256,512))
def base(mode):
    need(mode in MODE,'suite')
    return 6 if mode=='six' else 66
def actual(k):return 'q0' if k=='q0_repeat' else k
def samples(mode,pick):
    need(pick=='pick' or pick in possible(mode),'candidate')
    tags=('q0','q0_repeat',pick)
    for t in tags:yield ('layout',0,-1,t,1)
    if mode=='mosaic':
        for i in range(20):
            for t in tags[::1 if i%2 else -1]:yield ('scale',8+i,-1,t,1)
    for t in reversed(tags):yield ('warmup',1,-1,t,1)
    for j,p in enumerate(permutations(tags)):
        # Every tag is assigned to each letter twice. One prefix per input.
        for side in (0,1):
            for k in (range(3)if side==0 else (2,1,0)):
                triple=p[k:]+p[:k]
                for i,t in enumerate((triple[0],)+triple+triple[::-1]):
                    for r,label in enumerate(p):
                        yield ('lead'+str(r+1),j+2,side,label,4)
                    yield ('probe' if i else 'bridge',j+2,side,t,4)
def proof(mode,pick,seq):
    tags=('q0','q0_repeat',pick)
    pre=base(mode)
    need(len(seq)==pre+1008 and list(samples(mode,pick))==seq,'entire order')
    body=seq[pre:]
    counts=Counter(x[3]for x in body)
    need(counts=={z:336 for z in tags},'exposure')
    chrono=Counter()
    def moments(group):
        return [[sum(j**t for j,a in group if a==z)for t in range(4)]for z in tags]
    strata=hist=0
    for j in range(6):
        pair=[]
        for side in (0,1):
            start=84*(j*2+side)
            block=body[start:start+84]
            rows=[(i,r[3])for i,r in enumerate(block)if r[0]=='probe']
            need(len(rows)==18 and (not pair or [t for i,t in rows]==[t for i,t in pair][::-1]),'mirrored')
            words=[tuple(t for i,t in rows[a:a+3])for a in range(0,18,3)]
            need(sorted(words)==sorted(permutations(tags)),'all triples')
            need(all(r[:3]==[6,270,15566]for r in moments(rows)),'within-block polynomial balance')
            need(all(r[:3]==[6,51,595]for r in moments(list(enumerate(t for i,t in rows)))),'probe rank balance')
            h=Counter();trans=Counter()
            for i,t in rows:
                chrono[side,i,t]+=1
                prev=block[i-7:i]
                need(i>=7 and all(s[1]==j+2 and s[2]==side and s[4]==4 for s in prev),'same input history')
                need([r[0]for r in prev[:3]]==['lead1','lead2','lead3'] and
                     prev[:3]==prev[4:]and prev[3][0]in ('bridge','probe'),'context')
                h[t,tuple(v[3] for v in prev)]+=1
                trans[prev[3][3],t]+=1
            need(set(trans)==set(product(tags,repeat=2)) and set(trans.values())=={2},'ordered pairs')
            need(len(h)==9 and set(h.values())=={2}and len({v for t,v in h})==3,'history')
            strata+=len(h);hist+=sum(h.values())
            pair.extend((side*84+i,t)for i,t in rows)
        m=moments(pair)
        need(len({tuple(v)for v in m})==1,'joint cubic balance')
        if j==0:common=m[0]
        need(m[0]==common,'same moments')
        need(all(x[0]+y[0]==174 for x,y in zip(pair[:18],pair[18:][::-1])),'mirror axis')
    need(len(chrono)==108 and set(chrono.values())=={2},'cross-input positions')
    total=sum(r[4]for r in seq);score=sum(r[4]for r in seq if r[0]=='probe')
    return dict(sequence_sha=sha(encode(seq)),body=len(body),short=pre,rows=len(seq),work=total,
          full=total-3,words=total*WORDS,scored_jobs=score,scored_batches=hist,
          labels=3,history_cells=strata,prior_jobs=28,pair_moments=common,
          slots=len(chrono),per_slot=2,predecessor_count=2,units_per_role=score//3,
          qualification=None)
def search():
    """Exhaust all orders with at most two extra interior bridges.
    Relabeling the first triple as ABC removes a factor of six. The first
    unscored bridge is required. Additional bridges may repeat a gap.
    """
    counts=[];good=[]
    for k in range(3):
        all_cases=ordered=linear=quad=previous=0
        for skips in combinations_with_replacement(range(1,18),k):
            idx=[i+sum(t<=i for t in skips)for i in range(18)]
            s1=sum(idx);s2=sum(x*x for x in idx)
            for tail in permutations(WORDS3[1:]):
                all_cases+=1
                word='ABC'+''.join(tail)
                if any(sum(i*i for i,t in enumerate(word)if t==x)!=595 for x in 'AB'):continue
                ordered+=1
                if any(3*sum(i for i,t in zip(idx,word)if t==x)!=s1 for x in 'AB'):continue
                linear+=1
                if any(3*sum(i*i for i,t in zip(idx,word)if t==x)!=s2 for x in 'AB'):continue
                quad+=1
                c=Counter(word[i-1:i+1]for i in range(1,18)if i not in skips)
                if max(c.values())>2:continue
                previous+=1
                good.append([word,list(skips)])
        counts.append([all_cases,ordered,linear,quad,previous])
    need(counts[0][-1]==counts[1][-1]==0 and counts[2][-1]==2,'minimum')
    return dict(tested=counts,options=good,raw_factor=6)
def report():
    doc=search()
    out={}
    for key in MODE:
        s=list(samples(key,'pick'))
        out[key]=proof(key,'pick',s)
        for pick in possible(key):
            alt=proof(key,pick,list(samples(key,pick)))
            need(all(u=='sequence_sha' or alt[u]==v for u,v in out[key].items()),'equivalence')
    first=''.join('ABC'[ROLES.index(q[3])]for q in list(samples('six','pick'))[6:90]if q[0]=='probe')
    need(doc['options'][0]==[first,[6,12]],'canonical choice')
    return dict(schema=VERSION,layouts=out,enumeration=doc,device=None)
if __name__=='__main__':
    result=report()
    data=encode(result)
    f=HERE/'rot_order.json'
    if sys.argv[1:]==['--freeze']:
        with f.open('xb')as out:out.write(data)
    need(data==f.read_bytes(),'frozen rotation')
    print(result['enumeration'],result['layouts']['six']['pair_moments'])
