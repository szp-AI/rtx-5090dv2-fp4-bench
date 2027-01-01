"""After the original stage checks, review joint counters before releasing an admission summary."""
from pathlib import Path
import argparse,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit124 as a
from parents124 import control,bind117,counts,need,sha,enc
def records(base,binding=None):
    pairs=control.files(base)
    need(set(pairs) in [{105},{105,116},{105,116,106},{105,116,113},{105,116,106,113}],'stage sequence')
    if binding:
        scope=bind117.Scope(binding)
        for k,pair in pairs.items():control.same(scope,base,k,pair)
    reports=a.verified(pairs)
    out={}
    for k,pair in pairs.items():
        blob,meta=pair
        d=control.unpack(blob)
        obs=reports[k]['board']
        need(len(d['samples'])+len(d['rechecks'])==obs['polls'],'raw observations')
        out[str(k)]=dict(files=[sha(blob),sha(meta)],records=len(d['rows']),
             counts=obs,transfers=reports[k]['transfers'],samples=len(d['samples']),
             retries=len(d['rechecks']))
    if binding:scope.final()
    return dict(stages=out,series=a.load())
def negatives():
    # Two examples where the older target audit and a newly computed summary agree.
    cases=[([2,2,1,1,2,1],[2,2,2],1,2),([3,3,2,2,3,1],[3,3,3],2,1)]
    for row,sizes,good,bad in cases:
        q=[0,3,0,1,2,3,*sizes,good]
        d=dict(paired_queries=[q],samples=[{}]*15)
        note=counts.epoch.evidence(d,[row],20,2)
        counts.audit(note,d)
        q[-1]=bad
        counts.epoch.audit(note,d)
        try:counts.audit(note,d)
        except ValueError:pass
        else:raise AssertionError('accepted impossible dual observation')
    print('Accepted feasible and rejected impossible upper and lower endpoint examples')
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    action=ap.add_mutually_exclusive_group(required=True)
    action.add_argument('--records',type=Path)
    action.add_argument('--self-test',action='store_true')
    ap.add_argument('--binding',type=Path)
    x=ap.parse_args()
    if x.self_test:negatives()
    else:print(enc(records(x.records,x.binding)).decode('ascii'))
