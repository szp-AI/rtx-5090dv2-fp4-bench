"""Synthetic decision rehearsal only. Never saves any raw, projected or signed evidence."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import basis142 as b,view142 as v
u=b.u;ev=u.verified.ev;r=ev.prior;p=ev.p
sys.path.insert(0,str(b.ROOT/'r124'))
import run124 as runner,test132,fixture139
large=b.large
split=b.split
from unittest.mock import patch
from basis142 import need,enc,sha
def originals():
    src=test132.test118.example()
    src.update(test132.test130.sample())
    return src
def pair(k,origin,prev,win):
    large_stage=type(k) is int
    obj=large if large_stage else split
    if k not in (106,113,'trial'):return origin[k]
    d,info=[obj.r.unpack(x) for x in origin[k]]
    for m in d['rows']:m['event_ns']=u.ms137.from_float(m['event_ns'])
    for g in d['groups']:g['event_ns']=[u.ms137.from_float(x) for x in g['event_ns']]
    if not win:
        for m in d['samples']:m['W']=91
    raw=obj.pack(d)
    meta=obj.r.make(k,raw,info['transfers'],info['board'],prev)
    return [raw,obj.pack(meta)]
def demo(origin,stop):
    stages={};seen={};reports={};displays=[];active=[];docs={}
    while (k:=r.window.check_next(active,reports)) is not None:
        obj=large if type(k) is int else split
        local=pair(k,origin,seen,k==stop)
        z=obj.r.review(k,local,seen)
        need(r.b.paired.gate(*local,obj.r.unpack)==z['board'],'joint counts')
        seen[k]=local;reports[k]=z;active.append(k)
        if k in p.ACTIVE:docs[k]=obj.r.unpack(local[0])
        if type(k) is int:stages[k]=local
        record=p.compare(k,local,z,obj.r.unpack)
        displays.append(ev.expand(record,obj.r.unpack(local[0])))
    result=r.window.summary(active,reports,seen)
    need(result['selected_stage']==stop,'promotion')
    prior=ev.pack(displays)
    info,projection=ev.read(prior)
    need(info['selected_stage']==stop,'projected decision')
    old=b.view.screens_data(prior,docs,'synthetic')
    extended=v.project(old,docs)
    ext={101:seen['trial'][0]} if 'trial' in seen else {}
    decision=select(stages,ext)
    need(len(extended['records'])=={106:1,'trial':2,113:3,None:3}[stop],'profile count')
    return stages,ext,decision
def select(stages,extra):
    # Substitute in-memory input bytes only. The real selector, numerical reviews and metric checks run as usual.
    with patch.object(runner.audit.control,'files',lambda base:stages):
        decision,details,hashes=runner.audit.screens(True,dict(extra))
    need(set(hashes)==set(map(str,stages)),'large receipts')
    pick=decision['selected']
    if not pick:return None
    program=pick['executable']
    runner.dr.validate(program)
    prefix=pick['prefix']
    return [pick['rank'][3],program['tag'],prefix and prefix['label']]
def tiles(nominate,edge=False):
    f=fixture139
    inputs={'plans':b.tile.plans()}
    pairs={};out={};docs={};links=[];meters=[]
    while (k:=f.view.next_stage(list(pairs),out)) is not None:
        d=f.test_case(k,nominate,edge)
        inputs['profiler']=(None,None,d.get('host_sizes'))
        plan=f.run.create(k,inputs,pairs,out)
        if k in ('matched','drawn'):d.update(screen=plan['screen'],previous=plan['previous'])
        need(all(d[x]==y for x,y in plan.items() if x not in
             ('rows','draws','groups','input_readback','complete')),'synthetic input')
        reports=f.evaluate(k,d)
        state=f.state(d,k)
        need(f.view.tie(k,d,state)['polls']==len(d['samples']),'sample count')
        pairs[k]=[large.pack(d),large.pack(state)]
        out[k]=reports
        if k==97:continue
        if k in (96,83):docs[k]=d
        meters.append(b.view.m.export(k,d))
        links.append([k,sha(pairs[k][0]),sha(pairs[k][1]),reports['words']])
    prior=b.view.package(139,'synthetic',links,meters)
    return v.project(prior,docs),pairs
def simulate():
    src=originals()
    for stop,expected in [(106,[106,'c31',None]),('trial',[101,'s08',None]),(113,[113,'c31','tap1']),(None,None)]:
        stages,extra,decision=demo(src,stop)
        need(decision==expected,'synthetic branch '+str((stop,decision)))
    for early,edge,expected in [(True,False,[96,'a61',None]),(False,False,[93,'m2e-128',None]),(False,True,None)]:
        result,files=tiles(early,edge)
        need(len(files)==(2 if early else 4 if edge else 5),'tile stop')
        need(len(result['records'])==(1 if early else 2),'tile profiles')
        attached={**extra,97:files[97][0],96:files[96][0]}
        if 'drawn' in files:attached[93]=[files[j][0] for j in (83,'matched','drawn')]
        choice=select(stages,attached)
        need(choice==expected,'synthetic continuation '+str(choice))
    print('Seven synthetic transitions. No device, signature, saved evidence or duration result.')
if __name__=='__main__':simulate()
