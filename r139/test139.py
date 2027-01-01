"""Offline admission, scope and failure tests. No synthetic record can pass the local verifier."""
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
from tempfile import TemporaryDirectory
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture139 import parent_inputs,need,enc,sha,view,c,t,test_case,evaluate,TAGS,rejection,state
from fixture139 import fake
def eligible(files,results,cases,alternative,positive):
    import profile130,session139,inputs139,receive139
    need(not profile130.unresolved([session139,inputs139,receive139,view,c,t]),'undefined global')
    opts=t.run124.g.r
    expect={k:dict(v,source_sha256=sha(files[k][0])) for k,v in results.items()}
    cuts=t.link83.map_limits(cases[97])
    base=dict(witness=expect[97],screen=expect[83],matched=cuts,long_result=None)
    t.link83.same(cuts,expect[83]['capacity_blocks'])
    need(not opts.choices(96,expect[96]),'no initial pick')
    assert_slots=cases[97]['device_capacity']
    need(all(assert_slots[n]==v for n,v in expect[96]['capacity_blocks'].items()),'witness occupancy')
    previous=None;stages=[]
    for k in t.D.STAGES:
        d=cases[k]
        need(d['previous']==previous and d['screen']==sha(files[83][0]),'predecessor')
        cur=dict(expect[k],stage=k,screen=d['screen'],previous=d['previous'])
        previous=cur['source_sha256']
        stages.append(cur)
    chain=dict(ranked_first=['m2e',128],screen=sha(files[83][0]),stages=stages,
               eligible_long=True,new_speed_claim=False)
    passed=dict(base=base,confirmation=chain,verdict=t.link93.validate(base,chain))
    pick=opts.advance93(passed)
    need(len(pick)==1 and pick[0]['rank'][-2:]==[93,'m2e-128'],'confirmation policy')
    take=opts.choices(96,dict(positive,source_sha256=sha(alternative[0])))
    need(len(take)==1 and take[0]['rank'][-2:]==[96,'a61'],'alternative pick')
    # Only pre-evaluated summaries are used here. The signed raw reader rejects each synthetic case.
    for stages,chosen in [(TAGS[:2],96),(TAGS[:3],None),(TAGS[:4],None),(TAGS,93)]:
        docs={k:files[k] for k in stages};reports={k:results[k] for k in stages}
        if chosen==96:docs[96]=alternative;reports[96]=positive
        if len(stages)==3:reports[83]=dict(reports[83],timing_usable=False)
        if len(stages)==4:reports['matched']=dict(reports['matched'],passes=False)
        def demand(src):
            expected={j:docs[j][0] for j in (97,96)}
            if chosen==93:expected[93]=[docs[j][0] for j in (83,'matched','drawn')]
            need(src==expected,'raw inputs and routing')
            return dict(selected=({93:pick[0],96:take[0]}).get(chosen)),{}
        with patch.object(t.run124.g,'assess',demand):
            cut=view.decide(docs,reports,{k:{} for k in stages},None)
            need(cut['selected_stage']==chosen and cut['continuous_result'] is None,'end state')
def acceptance():
    plans,files,results,cases=parent_inputs()
    a=test_case(96,nominate=True)
    positive=evaluate(96,a)
    need(positive['results']['candidates']==['a61'] and
         view.next_stage([97,96],{97:results[97],96:positive}) is None,'stop at first family')
    eligible(files,results,cases,fake(96,a),positive)
    d=test_case('matched',edge=True)
    z=evaluate('matched',d)
    need(z['results']['common']==[6,8] and z['passes'] is False,'event precision boundary')
    prefix={k:results[k] for k in TAGS[:3]}
    need(view.next_stage(list(TAGS[:4]),dict(prefix,matched=z)) is None,'no draw after failed pair')
    refused=deepcopy(results[83])
    refused['timing_usable']=False
    prefix[83]=refused
    need(view.next_stage(list(TAGS[:3]),prefix) is None,'unusable clock')
    count=0
    allcode=view.sources()
    history={}
    tests=0
    for k in TAGS:
        pair=files[k];z=cases[k];n=len(z['rows'])
        tests+=rejection(view.analyze,k,pair,{j:files[j] for j in history},history,allcode)
        history[k]=results[k];count+=n
        need(view.times(z)==(n,0),'event representation')
        for name in state(z,k)['transfers']:
            changed=state(z,k)
            changed['transfers'][name]+=1
            tests+=rejection(view.tie,k,z,changed)
        altered=state(z,k)
        altered['board']['observations'][3][2]=0
        tests+=rejection(view.tie,k,z,altered)
        for dest,field,val in [(z['samples'][0],'W',0),
                               (z['rows'][12],'event_ns',30500001),
                               (z['rows'][12],'wall_ns',1)]:
            source=dest[field]
            try:
                dest[field]=val
                tests+=rejection(view.tie,k,z,state(z,k))
            finally:dest[field]=source
    need(count==10224 and tests==65,'test coverage')
    tests+=rejection(view.next_stage,[97,83],{97:None,83:None})
    tests+=rejection(view.next_stage,[97,96],{96:None,97:None})
    tests+=rejection(view.next_stage,[97,96,83,'drawn'],dict(prefix,drawn=None))
    with TemporaryDirectory() as tmp:
        for k in (96,'drawn'):
            d=cases[k];lock=Path(tmp)/(str(k)+'.test')
            c.reserve(lock,d,k)
            original=lock.read_bytes()
            try:c.reserve(lock,d,k)
            except FileExistsError:tests+=1
            else:raise AssertionError('exclusive reservation')
            need(original==lock.read_bytes(),'overwritten')
    print('In memory',count,'tested failures',tests,'No measurement')
if __name__=='__main__':acceptance()
