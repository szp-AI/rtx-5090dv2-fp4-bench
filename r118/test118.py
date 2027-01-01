"""Synthetic offline review tests. No performance report is written or returned."""
from pathlib import Path
from unittest.mock import patch
from copy import deepcopy
import gzip,sys,base64
sys.path.insert(0,str(Path(__file__).resolve().parent))
import review118 as r,inputs118 as h,session118 as s
from inputs118 import need,digest,enc
import test105,test106,test113
def example():
    a=test105.full()
    e=h.aux.frozen()
    q=h.p.schema()
    modified=dict(q,cases=e['rows'],inputs=e['inputs'])
    with patch.object(h.p,'schema',lambda:modified):
        b=test105.full()
    b['plan']=digest(enc(e))
    docs={105:a,116:b,106:test106.full(),113:test113.full()}
    prior={}
    for k,d in docs.items():
        if k in (106,113):d['validation']=base64.b64encode(prior[105][0]).decode()
        z=s.pack(d)
        polls=[[2,2,2,2,2,2] for q in d['paired_queries']]
        board=r.guard.evidence(d,polls,len(d['samples'])+5,2)
        info=r.make(k,z,r.expected(k,d),board,prior)
        prior[k]=[z,s.pack(info)]
    return prior
def changed(pairs,k,fn,meta=False):
    doc=r.unpack(pairs[k][0]);info=r.unpack(pairs[k][1])
    fn(info if meta else doc)
    z=s.pack(doc)
    if not meta:info['payload']=digest(z)
    return [z,s.pack(info)]
def reject(fn,*args):
    try:fn(*args)
    except ValueError:return 1
    raise AssertionError('fault passed')
def check():
    pairs=example();checked=r.verify_all(pairs)
    need(list(checked)==[105,116,106,113],'verified')
    tests=0
    for k,z in checked.items():
        need(r.summary(k,z)['stage']==k,'summary')
        for fn in [lambda d:d['acquisition'].update({'receiver118.py':'0'*64}),
            lambda d:d['board'].update(context=1),
            lambda d:d['board']['observations'][0].__setitem__(5,0),
            lambda d:d['transfers'].update(results=True),
            lambda d:d['transfers'].update(inputs_after=0),
            lambda d:d['transfers'].update(seeded=0),
            lambda d:d.update(previous={'0':['0'*64]})]:
            tests+=reject(r.review,k,changed(pairs,k,fn,True),pairs)
        for fn in [lambda d:d['rows'][-1].update(errors=1),lambda d:d['checkpoints'].insert(13,d['checkpoints'][12]),
            lambda d:d['samples'][15].update(C=64)]:
            tests+=reject(r.review,k,changed(pairs,k,fn),pairs)
    for fn in [lambda d:d['rows'][7].update(index=0),lambda d:d['rows'][0].update(result='0'*64),
        lambda d:d['input_readback'].pop(),lambda d:d['rows'][200].update(state='keep')]:
        tests+=reject(r.review,116,changed(pairs,116,fn),pairs)
    for k in (106,113):
        tests+=reject(r.review,k,pairs[k],{105:pairs[105]})
        tests+=reject(r.review,k,changed(pairs,k,lambda d:d.update(validation='')),pairs)
        tests+=reject(r.review,k,pairs[k],dict(pairs)|{116:[pairs[116][0],pairs[105][1]]})
    print('Four synthetic records verified. Rejected',tests,'alterations.')
if __name__=='__main__':check()
