"""Freeze eligible kernels, source hashes, reference identities and input families."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import *
import fp4_choices as choices
import matched
def eligible(d):
    return [k for k,v in d['cases'].items() if v['spill_free'] and v['equal_code']==k]
def cases():
    b=read(root/'fp4_compile.json')
    keys=eligible(b)
    need(len(keys)==44 and len(set(b['cases'][k]['text_sha256'] for k in keys))==44,'unique code')
    need(len(b['cases'])==len(choices.candidates())==56 and b['coverage']==choices.verify_layout(),'coverage')
    need(all(v['plan']==choices.candidates()[k] and v['spill_free']==(v['stores']==v['loads']==v['stack']==0)
             and v['text_sha256']==b['cases'][v['equal_code']]['text_sha256'] for k,v in b['cases'].items()),'compiler metadata')
    return b['cases']
def pool():
    q=cases()
    return sorted(k for k,v in q.items() if v['spill_free'] and v['equal_code']==k)
def all_arms(original):
    out=dict(original);d=cases()
    for k in pool():
        arm={f:d[k][f] for f in ('image','ptx','source','reg','grid','nt')}
        if k in out:need(all(out[k][f]==x for f,x in arm.items()),'control provenance')
        else:out[k]=arm
    need(len(out)==52 and len(set(v['image'] for v in out.values()))==52,'total arms')
    return out
def load_bins(release,nv,keys):
    pinned=cases();keys=list(keys)
    need(all(k in pool() for k in keys),'unlisted image')
    images,m=choices.compile_set(release,nv,keys,verbose=False)
    for k in keys:
        actual=m['cases'][k]
        for field,text in actual.items():
            if field not in ('equal_listing','equal_code'):need(pinned[k][field]==text,'recompile '+k+' '+field)
    return images
def create(release,folders):
    primary,_,_,_=choices.setup(release)
    arms=all_arms(primary)
    schedule=list(matched.screen(pool(),'q0',[2,3],'FP4-44/1'))
    rule=dict(revision=1,arms=arms,main_manifests=[read(v/'lock.json')['manifest'] for v in folders],
       input_controls=[dict(lock=read(v/'lock.json'),plan=read(v/'plan.json')) for v in folders],
       stream_rule=RULE,rate=GOAL,exposure_ns=DURATION,minimum_count_at_1800s=(GOAL*1000*DURATION+OPS-1)//OPS,
       screen=dict(tags=pool(),baseline='q0',salt='FP4-44/1',inputs=[2,3],batches=len(schedule),
          digest=sha(encode(schedule)),nominate=['eight','changed_scale']),
       paired=dict(bits=matched.ORDER,design=matched.layout(),holdout_inputs=list(range(1,9))),
       fallback='q0',device_observation=False)
    return rule
if __name__=='__main__':
    q=create(Path(sys.argv[1]).resolve(),[Path(x).resolve() for x in sys.argv[2:]])
    f=root/'stream_plan.json'
    if f.is_file():need(read(f)==q,'new plan differs')
    else:print(save(f,q,False))
    print('Eligible including R61',len(q['arms']),'new screen',q['screen']['batches'],'batches')
