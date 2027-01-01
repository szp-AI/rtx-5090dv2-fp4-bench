from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import view142 as v,core142 as c
from basis142 import need,enc,view,u,plan,large,split
def sample():
    import test140 as t,fixture137,fixture139,test132
    yield view.synthetic(1),{137:fixture137.fixture(1)}
    pairs=test132.test118.example()
    pairs.update(test132.test130.sample())
    docs={}
    for k in (106,'trial',113):
        d=(split.r if k=='trial' else large.r).unpack(pairs[k][0])
        # Match test140.older and its ineligible synthetic meter. Only generated fixture times change.
        for z in d['rows']:z['event_ns']=u.ms137.from_float(z['event_ns'])
        for group in d['groups']:
            group['event_ns']=[u.ms137.from_float(t) for t in group['event_ns']]
        for row in d['samples']:row['W']=91
        docs[k]=d
    yield t.older(),docs
    yield t.tile_fixture(),{k:fixture139.test_case(k) for k in (96,83)}
def failure(fn,fragment):
    try:fn()
    except ValueError as ex:
        need(fragment in str(ex),str(ex))
        return
    raise ValueError('accepted '+fragment)
def swapped(x,labels,i,new):
    y=[v.copy() for v in x];remaining=new-y[i][4]
    need(remaining>0,'strict increase')
    for j,t in enumerate(labels):
        if t!=labels[i] or j==i:continue
        take=min(remaining,y[j][4]-y[j][3])
        y[j][4]-=take
        remaining-=take
        if remaining==0:break
    y[i][4]=new
    need(remaining==0 and all(r[3]<=r[4] for r in y),'funded redistribution')
    need(sum(r[4] for j,r in enumerate(y) if labels[j]==labels[i])==
         sum(r[4] for j,r in enumerate(x) if labels[j]==labels[i]),'identical per-label sum')
    return y
def changes(pack,docs):
    n=[0,0,0,0]
    for r in pack['records']:
        k=r['stage'];data=docs[k];xs=r['counts'];bs=r['blocks']
        seq=c.labels(plan(k))
        if k==137:
            q=u.graph.p.verify()
            old=u.review137.profile(data,q)
            raw=[]
            for g in data['groups']:
                byname={x['name']:x for x in g['raw']}
                raw.extend(byname[t] for t in g['planned'])
        for i,label in enumerate(seq):
            e,a,_,_,w=xs[i]
            upper=r['summary'][label]['warps']
            c.checked([e,a,2139095040,1,a*upper],upper)
            need(e>a,'test clock room')
            for j,(m,reason) in enumerate([(e*48,'device warps'),(e*upper,'kernel warps per elapsed'),(a*upper,'kernel warps per active')]):
                if j==1 and upper==48:continue
                altered=swapped(xs,seq,i,m+1)
                if not j and k==137:
                    for z,a1 in zip(raw,altered,strict=True):z['counters']=a1
                    need(u.review137.profile(data,q)==old,'graph grouped view must be identical')
                    if i==0:failure(lambda:c.extract(k,data,None),reason)
                    for z,a1 in zip(raw,xs,strict=True):z['counters']=a1
                    n[3]+=1
                failure(lambda:c.summarize(k,bs,altered),reason)
                n[j]+=1
        def flip(obj,field,value,reason):
            was=obj[field]
            try:
                obj[field]=value
                failure(lambda:c.extract(k,data,None),reason)
            finally:obj[field]=was
        g=data['groups'][0];entry=g['raw'][0]
        flip(g,'passes',True,'one-pass')
        flip(g,'dropped',1,'one-pass')
        flip(g,'manual',False,'one-pass')
        flip(g,'metrics',g['metrics'][::-1],'one-pass')
        flip(g,'planned',g['planned'][::-1],'planned')
        flip(g,'raw',g['raw'][:-1]+[entry],'bijection')
        flip(g['event_ns'],0,False,'event')
        for h in [False,1.5,0,2**53]:flip(entry['counters'],0,h,'numbers')
        row=next(t for t in data['rows'] if t['phase']=='profiled')
        flip(row,'nt',row['nt']*2,'shape')
        flip(row,'slot',1,'slot')
        flip(row,'index',9,'input')
        c.verify(r)
    return n
if __name__=='__main__':
    argv=sys.argv[1:]
    need(argv in ([],['--pipe']),'test mode')
    numbers=[0]*4
    for prev,docs in sample():
        entry=v.project(prev,docs)
        numbers=[a+b for a,b in zip(numbers,changes(entry,docs),strict=True)]
        if argv:print(enc(entry).decode(),flush=True)
    need(numbers==[960,912,960,192],'challenge count')
    if argv:print(enc(['synthetic',numbers]).decode())
    else:print('Synthetic tests',numbers,'plus 84 record checks. No measurements')
