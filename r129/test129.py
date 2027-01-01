"""Offline tests. Do not enter either session or touch private markers."""
from pathlib import Path
from itertools import permutations,product
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents129 import a,b,need,large,split,check
import inputs129 as ref,review129 as r
def denied(fn,*args):
    try:fn(*args)
    except ValueError:return 1
    raise AssertionError('accepted invalid state')
def aligned():
    u=a.p.schema()
    q=b.schedule.proof()
    need(ref.mapping(u,q)==[*range(16),None,*range(16,44)],'index')
    count=0
    for i in range(45):
        if i==16:continue
        bad=deepcopy(q)
        bad['inputs'][i][0]='0'*64
        count+=denied(ref.mapping,u,bad)
    for i,row in enumerate(q['order']):
        if row[1]==16:continue
        old=row[-1]
        row[-1]='0'*64
        count+=denied(ref.mapping,u,q)
        row[-1]=old
    return count
def order():
    expect=[105,116,106,'basis','partial','trial',113]
    need(list(r.PRIORITY)==expect,'study order')
    n=0;fail=0
    for bits in product([False,True],repeat=3):
        wins=dict(zip([106,'trial',113],bits))
        first=next((k for k in wins if wins[k]),None)
        b={k:dict(policy=dict(timing_usable=True,results=dict(candidates=['fixture'] if wins.get(k) else []))) for k in expect}
        active=[]
        done={}
        while (k:=r.check_next(active,done)) is not None:
            active.append(k);done[k]=b[k]
        p=expect[:expect.index(first)+1] if first is not None else expect
        need(p==active,'stop rule')
        z=r.summary(p,done,{k:[b'synthetic',b'only'] for k in p})
        need(z['selected_stage']==first,'first eligible screen')
        n+=1
        if first is not None:
            b[first]['policy']['timing_usable']=False
            fail+=denied(r.check_next,active,done)
            b[first]['policy']['timing_usable']=True
        if len(p)<len(expect):fail+=denied(r.check_next,expect,b)
        if first is None:
            for bad in permutations(expect):
                if list(bad)!=expect:fail+=denied(r.check_next,list(bad),b)
            for j in range(len(p)):
                invalid=p[:j]+p[j+1:]
                fail+=denied(r.summary,invalid,{k:b[k] for k in invalid},{})
    return n,fail
def fixtures():
    import test118,test126
    x=test118.example()
    y=test126.sample()
    reports=large.r.verify_all(x)
    for k,(raw,meta) in x.items():
        need(b.paired.gate(raw,meta,large.r.unpack)==reports[k]['board'],'joint')
    for k,pair in y.items():reports[k]=split.r.review(k,pair,y)
    need(set(reports)==set(r.PRIORITY),'all stages')
    for k,z in reports.items():
        if k in (106,'trial',113):r.selected(k,z)
    return len(reports)
if __name__=='__main__':
    before=check()
    import test_profile126
    test_profile126.test()
    print('Mapping mutations',aligned(),'paths and rejected policy mutations',order(),'CPU fixtures',fixtures())
    need(check()==before,'source changes')
