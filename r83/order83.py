"""Repeated two-predecessor sequences at three block sizes; no device access."""
from collections import Counter
from itertools import permutations
BASE=['q0','c8x64']
NEW=['m2l','m2h','m2e','m4l','m4h','m4e']
TAGS=BASE+NEW
SIZES=[64,128,256]
MODES=['off','EATRW']
def need(q,s):
    if not q:raise ValueError(s)
def groups():
    out=[]
    orders=list(permutations(SIZES))
    for mode in MODES:
        for i,order in enumerate(orders):
            for rank,nt in enumerate(order):
                h=SIZES.index(nt)
                start=(i+3*h)%8
                step=[1,3,5,7][(i+h)%4]
                ring=[TAGS[(start+step*j)%8] for j in range(8)]
                if mode=='off':
                    tags=[ring[(q+n)%8] for q in range(8) for n in (0,2,3,4,5,7,1,6)]
                else:
                    tags=ring+ring[::-1]
                out.append(dict(index=3+i,nt=nt,rank=rank,mode=mode,tags=tags))
    return out
def warm():
    for index in range(3):
        for k in range(3):
            nt=SIZES[(index+k)%3]
            for slot in range(8):
                yield ('warm' if index else 'layout',index,nt,slot,TAGS[(slot+index+k)%8])
def schedule(spec):
    yield from warm()
    for q in spec['order']:
        for j,t in enumerate(q['tags']):
            yield ('plain' if q['mode']=='off' else 'profiled',q['index'],q['nt'],j,t)
def check(order):
    need(len(order)==36 and order[:18]==[q for q in order if q['mode']=='off'],'volume and order')
    for mode in MODES:
        gs=[q for q in order if q['mode']==mode]
        need(len(gs)==18 and [x['index'] for x in gs]==[i for i in range(3,9) for _ in range(3)],'inputs')
        need([q['rank'] for q in gs]==[0,1,2]*6,'rank')
        need(Counter(tuple(q['nt'] for q in gs[i:i+3]) for i in range(0,18,3))==
             Counter(permutations(SIZES)),'all width orders')
        for g in gs:
            tags=g['tags']
            if mode=='off':
                need(len(tags)==64 and all(Counter(tags[i:i+8])==Counter(TAGS) for i in range(0,64,8))
                    and all(Counter(tags[i::8])==Counter(TAGS) for i in range(8)),'rows and positions')
                history=Counter((tags[j-2],tags[j-1]) for j in range(64) if j%8>=2)
                need(len(history)==16 and set(history.values())=={3},'history replication')
                palette=tags[::8]
                need(tags==[palette[(r+k)%8] for r in range(8) for k in (0,2,3,4,5,7,1,6)],'cyclic order')
            else:
                need(len(tags)==16 and tags==tags[::-1] and Counter(tags[:8])==Counter(TAGS),'paired profile')
    return order
if __name__=='__main__':
    q=check(groups())
    z=Counter(k[0] for k in schedule(dict(order=q)))
    need(z==dict(layout=24,warm=48,plain=1152,profiled=288),'schedule')
    print(dict(z))
