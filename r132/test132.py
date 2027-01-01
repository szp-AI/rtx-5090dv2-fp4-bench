"""Constructed, in-memory screens. No real timing samples are accepted or written."""
from pathlib import Path
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents132 import need,enc,sha,window,large,split,b,effects101,effects106,assess113
import test118,test130,project132 as p,review132 as review
def fail(fn,*args):
    try:fn(*args)
    except (ValueError,KeyError):return 1
    raise AssertionError('bad input accepted')
def make():
    x=test118.example()
    x.update(test130.sample())
    out={};negative={};plain=[]
    for k in window.PRIORITY:
        v=large.r if type(k) is int else split.r
        result=v.review(k,x[k],x)
        d=v.unpack(x[k][0])
        need(b.paired.gate(*x[k],v.unpack)==result['board'],'joint counts')
        z=out[k]=p.compare(k,x[k],result,v.unpack)
        if k not in p.ACTIVE:continue
        rows=[row for row in d['rows'] if row['phase'] in ('plain','draw')]
        recovered,_=p.recover(k,z)
        for r,m in zip(rows,recovered,strict=True):
            need(all(r[key]==m[key] for key in m),'round trip')
        cal=[r for r in rows if r['phase']=='plain']
        probes=[r for r in rows if r['phase']=='draw']
        fields='index slot tag include_start begin_ns submit_ns end_ns checked_ns event_ns'.split()
        plain.append([k,[[r[f] for f in fields] for r in cal],p.summarize(z)['panels']])
        if k=='trial':bad=effects101.analyze(rows,False)
        else:bad=(effects106 if k==106 else assess113).analyze(cal,probes,False)
        negative[k]=dict(z,usable=False,scoring=sha(enc(bad)))
        need(not p.summarize(negative[k])['candidates'],'unusable screen')
    return out,negative,plain
def cases():
    entries,negative,plain=make()
    rejected=0
    for k in (106,'trial',113,None):
        z=[]
        for key in window.PRIORITY:
            z.append(entries[key] if key not in negative or key==k else negative[key])
            if key==k:break
        data=review.pack(z)
        result=review.read(data)
        need(result['selected_stage']==k and result['continuous_result'] is None,'termination')
        replay=review.panel_rows(data,result)
        need(enc(replay['panels'])==enc(plain[:len(replay['panels'])]) and
             len(replay['panels'])==sum(v['stage'] in p.ACTIVE for v in z),'panel export')
        rejected+=fail(review.read,review.pack(z[:-1]))
        rejected+=fail(review.read,review.pack(z+[entries[105]]))
        rejected+=fail(review.read,dict(data,kind='CPU fixture'))
        rejected+=fail(review.read,dict(data,timing_digest='0'*64))
    for k in window.PRIORITY:
        sample=entries[k]
        rejected+=fail(p.summarize,dict(sample,unexpected=True))
        rejected+=fail(p.summarize,dict(sample,pair=[0,1]))
        rejected+=fail(p.summarize,dict(sample,rows=sample['rows']-1))
        if k not in negative:continue
        rejected+=fail(p.summarize,dict(sample,scoring='0'*64))
        rejected+=fail(p.summarize,dict(sample,bits=sample['bits'][:-1]))
        rejected+=fail(p.summarize,dict(sample,usable=1))
        for fn in (lambda z:z['vectors'].pop(),lambda z:z['bits'].__setitem__(0,True),
                   lambda z:z['vectors'][0].__setitem__(3,0),lambda z:z['vectors'][4].__setitem__(0,0),
                   lambda z:z['vectors'][0].__setitem__(2,z['vectors'][0][2]+1),
                   lambda z:z['vectors'][0].__setitem__(4,z['vectors'][0][4]+1)):
            v=deepcopy(sample);fn(v)
            rejected+=fail(p.summarize,v)
    return dict(kind='CPU fixture',panels=plain,negative=rejected)
if __name__=='__main__':
    d=cases()
    if sys.argv[1:]==['--pipe']:print(enc(d).decode())
    else:
        need(len(sys.argv)==1,'option')
        print('CPU fixtures',sum(len(e[2]) for e in d['panels']),'panels, 4 exits, rejected',d['negative'])
