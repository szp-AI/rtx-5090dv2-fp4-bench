"""Controlled comparisons and malformed-record checks for rot_trial, CPU only."""
from pathlib import Path
from unittest.mock import patch
from copy import deepcopy
import base64,gzip,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import rot_sim as sim,rot_trial as t,rot_run as live
from rot_trial import bp,NS,need,encode,sha,order
EXPECTED={'null':[0,0,0],'gain':[8,8,48],'lag8':[8,0,24],'lag8+16':[8,8,44],
          'one_side':[4,4,24],'one_input':[0,0,8],'alias':[4,0,24],'mixture':[8,8,46]}
def reject(fn,*args):
    try:fn(*args)
    except ValueError:return 1
    raise ValueError('test action accepted')
def truth(case,score):
    q=score['relative_counts']
    need([q[k] for k in ('raw','matched','inputs')]==EXPECTED[case],'raw versus balanced')
    if case in ('null','gain','lag8','mixture'):
        change=4000000 if case in ('gain','mixture') else 0
        for block in score['matched'].values():
            for both in block.values():
                for result in both:
                    need(result['control_ns_floor']-result['candidate_ns_floor']==change,'balanced effect')
    if case in ('lag8','lag8+16'):
        keys=t.read(t.PUB/'rot_bias.json')['patterns'][case[3:]]['by_axis']
        for gap,col in score['matched'].items():
            for axis in col.values():
                need([v['gain_ppm_floor']for v in axis]==keys[gap]['example_ppm_floor'],'known delay')
    need(score['qualification']is None,'no duration')
def mutations(d):
    n=len(d['rows']);m=len(d['samples']);tag=d['prior']['pick']
    changes=[
      [['readback','additional_device_calls'],1],[['readback','trace'],'a'*64],
      [['readback','bytes'],0],[['readback','jobs'],0],[['readback','schema'],'invalid'],
      [['kind'],'observation'],[['fixture'],False],[['complete'],False],[['plan'],'0'*64],
      [['sources','rot_run.py'],'0'*64],[['arms',tag,'grid'],1],
      [['device_capacity',tag],0],[['device_capacity','q0'],32],
      [['end_ns'],175*NS],[['end_ns'],1],[['seen'],False],[['final_check'],False],[['after_release'],False],
      [['prior','pick'],'q0'],[['prior','choice'],'a'*64],[['prior','scope'],'b'*64],
      [['prior','capture'],'1'*64],[['prior','family'],'other'],
      [['gpu_clients','records',13,7],1],[['pdh_pair','reads',12,4],0],
      [['pdh_pair','reads',13,0],1],[['pdh_spacing','delays'],[[10,140000000]]],
      [['samples',0,'delta_mJ'],1],[['samples',11,'W'],170],[['samples',10,'util'],25],
      [['samples',12,'start_ns'],0],[['samples',11,'C'],60],[['samples',11,'start_ns'],11800000000],
      [['samples',12,'retry_bad'],1],[['samples',m-2,'sample_ns'],d['end_ns']+1],
      [['checkpoints',12,1],-1],[['checkpoints',2*n+13,1],-1],[['checkpoints',2*n+14,1],-1],
      [['checkpoints',17,0],0],[['checkpoints',18,1],0]]
    for i in (0,13,m//2,m-1):
        for k,v in [('limit',401),('enforced',399),('C',63),('flags',8),('W',0),('compute',.5),
                    ('external',35),('util',101),('clock',-1)]:
            changes.append([['samples',i,k],v])
    for i in sorted({0,n-1009,n-1008,n-1001,511,512,n-2,n-1,*([1023,1024]if n>1024 else [])}):
        row=d['rows'][i]
        for field,value in [('phase','unknown'),('index',-1),('side',10),('count',3),('tag','other'),
              ('words',row['words']-1),('errors',1),('boundaries',False),
              ('wall_ns',row['wall_ns']-1),('event_ns',row['event_ns']+1),
              ('begin_ns',row['include_start']),('include_start',0),('end_ns',row['checked_ns']),
              ('checked_ns',d['end_ns'])]:
            changes.append([['rows',i,field],value])
    return changes
def negative(d,record,link,plan):
    raw=base64.b64decode(record['raw']);proof=record['scope']
    n=reject(t.review,raw,proof,link)
    n+=reject(bp.audit,link['family'],d,raw,proof)
    n+=reject(t.review,gzip.compress(encode(d)+b' '),proof,link,True)
    n+=reject(t.review,raw,dict(proof,capture='0'*64),link,True)
    n+=reject(t.review,raw,dict(proof,target=proof['target'][:-1]),link,True)
    for field in ['choice','capture','scope']:
        n+=reject(t.review,raw,proof,dict(link,**{field:'a'*64}),True)
    bad=deepcopy(d)
    # Cache only the identical validated plan, while exercising independent
    # telemetry and record checks on every change. The live code has no cache.
    def exact(q):
        need(encode(q)==encode(link),'test link')
        return plan
    edits=mutations(d)
    with patch.object(t,'plan',exact):
        for keys,value in edits:
            parent=bad
            for k in keys[:-1]:parent=parent[k]
            key=keys[-1];v=parent[key]
            need(v!=value,'non-change')
            parent[key]=value
            n+=reject(t.check,bad,link,True)
            parent[key]=v
        n+=reject(t.check,dict(bad,rows=bad['rows'][:-1]),link,True)
        n+=reject(t.check,dict(bad,rows=bad['rows'][::-1]),link,True)
        n+=reject(t.check,dict(bad,extra=1),link,True)
    need(encode(bad)==encode(d),'test cleanup')
    return edits,n
def trial(mode,pick):
    none,q=sim.pilot(mode,None)
    need(reject(t.binding,mode,none,base64.b64decode(q['raw']),q['scope'])==1,'no nomination')
    link,prior=sim.prior(mode,pick)
    plan=t.plan(link)
    cases={};negative_count=0
    for case in sim.CASES:
        d,record=sim.holdout(plan,case)
        truth(case,record['summary']['score'])
        cases[case]=record
        if case=='null':
            changes,negative_count=negative(d,record,link,plan)
    return dict(pilot=prior,link=link,cases=cases,changes=changes,negative=negative_count)
def run():
    return dict(kind='simulation',device=None,studies={mode:trial(mode,tag) for mode,tag in [('six','p128'),('mosaic','c512')]})
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode and sys.argv[1:] in ([],['--pipe']),'usage')
    sys.addaudithook(live.fp_route.stop_external)
    x=run()
    if sys.argv[1:]:print(encode(x).decode('ascii'))
    else:print('Synthetic records only',[(k,len(v['cases']),v['negative'])for k,v in x['studies'].items()])
