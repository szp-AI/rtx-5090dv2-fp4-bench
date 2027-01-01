"""Pure CPU linkage, mutation and supplementary row tests, with no acquisition output."""
from pathlib import Path
from unittest.mock import patch
import sys,base64
sys.path.insert(0,str(Path(__file__).resolve().parent))
import parents130 as h,plan130,review130 as r,session130 as s
from parents130 import enc,need,sha,schedule as p
import testproof101 as numeric,test101 as trials
def partial():
    q=plan130.extra(p.proof())
    with patch.object(p,'proof',lambda:q):
        d=numeric.full()
    need(d['plan']==sha(enc(q)),'plan')
    return d
def sample():
    prior={}
    docs=dict(basis=numeric.full(),partial=partial(),trial=trials.full())
    for k,d in docs.items():
        if k=='trial':d['validation']=base64.b64encode(prior['basis'][0]).decode('ascii')
        payload=s.pack(d)
        polls=[[2,2,2,2,2,2] for z in d['paired_queries']]
        board=h.paired.epoch.evidence(d,polls,len(d['samples'])+5,2)
        meta=r.make(k,payload,r.stats(k,d),board,prior)
        prior[k]=[payload,s.pack(meta)]
    return prior
def replace(pair,update,meta=False):
    d,info=map(r.unpack,pair)
    update(info if meta else d)
    raw=s.pack(d)
    if not meta:info['payload']=sha(raw)
    return [raw,s.pack(info)]
def tests():
    pairs=sample()
    t=0
    for k,b in pairs.items():
        z=r.review(k,b,pairs)
        need(r.summary(k,z)['stage']==k,'valid case')
        for fn in [lambda d:d['acquisition'].update({'core130.py':'0'*64}),
            lambda d:d['board'].update(context=1),
            lambda d:d['board']['observations'][0].__setitem__(5,0),
            lambda d:d['transfers'].update(results=True),
            lambda d:d['transfers'].update(seeded=0),lambda d:d['transfers'].update(inputs_after=1),
            lambda d:d.update(previous={'absent':['0'*64]})]:
            t+=trials.rejected(lambda:r.review(k,replace(b,fn,True),pairs))
        for fn in [lambda d:d['rows'][-1].update(errors=1),lambda d:d['checkpoints'].pop(),
                   lambda d:d['samples'][14].update(C=65)]:
            t+=trials.rejected(lambda:r.review(k,replace(b,fn),pairs))
    for keep in ('basis','partial'):
        t+=trials.rejected(lambda:r.review('trial',pairs['trial'],{keep:pairs[keep]}))
        altered=dict(pairs);altered[keep]=[pairs[keep][0],pairs['trial'][1]]
        t+=trials.rejected(lambda:r.review('trial',pairs['trial'],altered))
    d=r.unpack(pairs['partial'][0])
    q=plan130.extra(p.proof())
    for row in d['rows']:
        for k,x in [('index',4),('side',6),('tag','q0'),('rounds',1),('result','0'*64),
                    ('words',0),('boundaries',1),('grid',0),('count',4),('begin_ns',0),('phase','draw')]:
            saved=row[k];row[k]=x
            try:t+=trials.rejected(lambda:r.check_rows(q,d))
            finally:row[k]=saved
    for fn in [lambda v:v['input_readback'].pop(),lambda v:v['device_capacity'].update(s08=1),
               lambda v:v['rows'].reverse(),lambda v:v['rows'].pop(),lambda v:v.update(complete=False)]:
        t+=trials.rejected(lambda:r.review('partial',replace(pairs['partial'],fn),pairs))
    print('CPU synthetic linkage only, stages',list(pairs),'rejected',t)
def joined():
    pairs=sample()
    fixtures={};reports={};tagged={}
    for k,pair in pairs.items():
        result=r.review(k,pair,pairs)
        a,b=map(r.unpack,pair)
        if k=='trial':
            a['validation']=base64.b64encode(tagged['basis'][0]).decode()
            result['policy']['validation']['source_sha256']=sha(tagged['basis'][0])
        a['fixture']=True
        body=s.pack(a)
        if k!='partial':result['policy']['source_sha256']=sha(body)
        aux=s.pack(r.make(k,body,r.stats(k,a),b['board'],tagged))
        tagged[k]=[body,aux]
        need(trials.rejected(lambda:r.review(k,tagged[k],tagged))==1,'test data accepted')
        fixtures[k]=[base64.b64encode(z).decode() for z in tagged[k]]
        reports[k]=result
    return dict(kind='CPU fixture only',stages=fixtures,checks=reports)
if __name__=='__main__':
    if sys.argv[1:]==['--joined']:
        print(enc(joined()).decode())
    elif sys.argv[1:]==['--pipe']:
        d=partial()
        z=r.supplement(d)
        print(enc(dict(kind='CPU test only',doc=dict(d,fixture=True),counts=z)).decode())
    else:
        need(len(sys.argv)==1,'option')
        tests()
