"""Offline tests with synthetic adapter IDs and provider observations, no driver calls."""
import sys,math,copy
from itertools import product
from types import SimpleNamespace as Box
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bind117 as b,adapter117 as a,engine117 as e,epoch117 as g
from bind117 import require
sys.path.insert(0,str(b.ROOT/'r78'))
import paired78 as p
fails=0
def reject(f,*args):
    global fails
    try:f(*args)
    except (ValueError,RuntimeError,FileExistsError):fails+=1;return
    raise AssertionError(f.__name__)
model=(0x10de,0x123)
point=(9,1,0)+model
other=(2,0,0)+model
L=0xA0B0C0D012345678
adapters={v:model+(0,b.MODEL) for v in [L,L+1]}
def geometry():
    good={L:(1,point),L+1:(1,other)}
    require(a.choose(point,adapters,good)==L,'disambiguate')
    for mapping in [{},{L:(2,point)},{L:(1,other)},{L:(1,point),L+1:(1,point)}]:
        reject(a.choose,point,adapters,mapping)
    for x in [(0,3,0,b.MODEL),model+(2,b.MODEL),model+(0,'different')]:
        reject(a.choose,point,{L:x},good)
    raw=bytes(range(16));key=bytes(range(32));sig=b.signature(key,raw)
    b.match(sig,key,L,(raw,L,1))
    for changed in [(raw,L,True),(raw,L+1,1),(raw,L,2),(raw[::-1],L,1),(bytes(16),L,1)]:
        reject(b.match,sig,key,L,changed)
    reject(b.match,sig,key[::-1],L,(raw,L,1))
shape=Box(target=L,adapters=adapters)
def name(i,k=L,node=0):
    return 'pid_3_luid_0x%08x_0x%08x_phys_%d_eng_%d_engtype_3d'%(k>>32,k&0xffffffff,node,i)
keys=[name(i,L+int(i>=3)) for i in range(5)]
def table(bits):
    return {k:((0,0.0) if t==1 else (0xc0000bba,math.nan)) for t,k in zip(bits,keys) if t}
class Feed:
    def __init__(self,items):
        self.it=iter(items)
    def reader(self,es):
        z=next(self.it)
        def read():
            if type(z) is str:raise RuntimeError(z)
            return z
        return read
def inspect(left,right):
    source=e.Source(Feed([left,right]),shape)
    a=source.reader(None);b=source.reader(None)
    v=p.read(a);w=p.read(b)
    union=p.Combined(v,w)
    require((left==e.MISS or v is left) and (right==e.MISS or w is right),'raw mappings')
    q=[0,int(bool(v))+2*int(bool(w)),0,1,p.MIN_RETRY+1,p.MIN_RETRY+2,len(v),len(w),len(union.names),len(union.bad)]
    p.rule(q,3)
    doc={'paired_queries':[q],'samples':[{}]*15}
    z=source.finish(doc)
    receipt=g.evidence(doc,source.rows,20,2)
    require(g.audit(receipt,doc)==z,'identity totals')
    return doc,receipt
def patterns():
    opts=list(product(range(3),repeat=5))
    tests=0;kept=0
    for u,v in product(opts,opts):
        tests+=1
        left=table(u) or e.MISS;right=table(v) or e.MISS
        want=(not any(u) and 1 in v[:3]) or (not any(v) and 1 in u[:3]) or any(x==y==1 for x,y in zip(u[:3],v[:3]))
        try:doc,rec=inspect(left,right)
        except ValueError:
            require(not want,'unexpected rejection')
            continue
        require(want,'accepted invalid')
        kept+=1
    require(tests==59049 and kept>16000,'coverage')
    print('Channel patterns',tests,kept,tests-kept)
def faults():
    row={keys[0]:(0,0.),keys[1]:(1,0.)}
    doc,rec=inspect(row,row)
    for i,v in enumerate([0,0,0,5,0,0]):
        z=copy.deepcopy(rec);z['observations'][0][i]=v
        reject(g.audit,z,doc)
    for i in range(6):
        z=copy.deepcopy(rec);z['observations'][0][i]=True
        reject(g.audit,z,doc)
    for i in ['management','context','observations','summary']:
        z=dict(rec);z[i]=0;reject(g.audit,z,doc)
    for miss in ['other failure','read 0xc0000bba rows 1']:
        reject(inspect,miss,row)
    for k in ['bad',name(8,L+9),name(8,L,1)]:
        reject(inspect,{**row,k:(0,0.)},row)
    for v in [math.nan,math.inf,-1,35.0]:
        reject(inspect,{**row,keys[2]:(0,v)},row)
    reject(inspect,row,{**row,keys[-1]:(0,36.)})
    reject(inspect,row,{**row,keys[-1].replace('3d','compute'):(0,.5)})
    src=e.Source(Feed([row,row]),shape)
    first=src.reader(None);second=src.reader(None)
    reject(second);first();reject(first);second()
    reject(src.reader,None)
    stub=lambda:row
    bad=e.Source(Box(reader=lambda stack:stub),shape)
    bad.reader(None);reject(bad.reader,None)
def seals():
    with TemporaryDirectory() as x:
        path=Path(x)/'seal.private'
        scope=b.Scope.__new__(b.Scope)
        scope._key=bytes(range(32))
        scope._expected=b.signature(scope._key,bytes(range(16)))
        parts=[b'one',b'two']
        g.link(scope,path,'test',parts)
        reject(g.link,scope,path,'test',parts)
        reject(g.verify,scope,path,'other',parts)
        reject(g.verify,scope,path,'test',parts[::-1])
        reject(g.verify,scope,path,'test',[b'onetwo'])
        scope._expected=scope._expected[::-1]
        reject(g.verify,scope,path,'test',parts)
        reject(g.link,scope,Path(x)/'public.txt','test',parts)
def boundaries():
    class Fake:
        adapters=shape.adapters
        target=L
        management_checks=1
        passes=0
        def check(self,dll=None,h=None):self.management_checks+=1
        def current(self,w):
            self.check()
            self.passes+=1
        def final(self):
            self.check()
    row={keys[1]:(0,3.)}
    s=Fake()
    hub=g.Epoch.__new__(g.Epoch)
    hub.bound=s;hub.source=e.Source(Feed([row,row]),s)
    hub.watch=None;hub.ended=False
    first=hub.source.reader(None);second=hub.source.reader(None)
    d=dict(rows=[],samples=[],seen=True,paired_queries=[],final_check=False,after_release=False)
    def sample(force=False):
        if not force:return
        first();second()
        d['paired_queries'].append([len(d['samples']),3,0,1,2,3,1,1,1,0])
        d['samples'].append({})
        return d['samples'][-1]
    w=Box(guard=sample,dll=None,h=None,doc=d)
    hub.bind(w)
    reject(hub.bind,w);reject(hub.mark,False);reject(hub.finish)
    for i in range(12):w.guard(True)
    reject(hub.mark,True)
    hub.mark(False)
    reject(hub.mark,False);reject(hub.mark,True)
    for i in range(5):
        w.guard(False)
        w.guard(True);d['rows'].append({})
    hub.mark(True);reject(hub.mark,True);reject(hub.finish)
    w.guard(True);d['final_check']=True
    w.guard(True);d['after_release']=True
    receipt=hub.finish()
    require(receipt['management']==24 and g.audit(receipt,d)['polls']==19,'check history')
    reject(hub.finish)
if __name__=='__main__':
    geometry();patterns();faults();seals();boundaries()
    print('Target association checks passed. Additional rejections',fails)
