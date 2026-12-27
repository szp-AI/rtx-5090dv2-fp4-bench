"""Classify samples by actual co-residency. The candidate speed decision uses
complete timed launches only. Diagnostic timestamps are auxiliary.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixtures import np,WARPS,need
POISON=0xa5a5a5a5
def validate(z,expected,p,detail):
    need(z.shape==(WARPS,129,4) and z.dtype==np.dtype('<u4'),'telemetry')
    seg=expected.shape[1]-1
    idx=np.arange(seg+1) if detail else np.array([0,seg])
    unused=np.ones(129,bool);unused[idx]=False
    need(np.all(z[:,unused]==POISON),'unexpected sample writes')
    raw=z[:,idx].astype(np.int64)
    ns=raw[:,:,0]+(raw[:,:,1]<<32)
    sm=raw[:,:,2]
    need(np.all(np.diff(ns)>0) and np.all(ns>0),'invalid marker')
    need(np.array_equal(raw[:,:,3],expected[:,idx]),'partial accumulator')
    w=8//p
    moved=np.any(sm!=sm[:,:1],axis=1)
    ids=sm[:,0]
    ca=ids.reshape(-1,w)
    need(np.all(ca==ca[:,:1]),'block membership')
    order=np.argsort(ids,kind='stable')
    unique,counts=np.unique(ids,return_counts=True)
    qualified=bool(not moved.any() and len(unique)==170 and np.all(counts==8))
    common=None
    if qualified:
        t=ns[order].reshape(170,8,-1)
        duration=t[:,:,-1].min(1)-t[:,:,0].max(1)
        common=int((duration>0).sum())
        qualified=common==170
    meta=dict(moved=int(moved.sum()),sms=len(unique),coincident=common,eligible=qualified)
    return meta,ns-ns.min(),ids
def relations(ns,ids,p):
    # Call only for a qualified, detailed run. Within each SM use a fixed
    # same-block neighbor, a matching neighbor in a different CTA when
    # available, and a shifted SM as a control. Each warp is one anchor.
    t=ns[np.argsort(ids,kind='stable')].reshape(170,8,-1)
    delta=np.diff(t)
    typical=float(np.median(delta))
    anchors=(delta>=max(150000.,3*typical))
    a,b,k=np.where(anchors)
    left=t[a,b,k];right=t[a,b,k+1]
    peers={'different_sm':((a+53)%170,b)}
    if p<8:peers['within_cta']=(a,b^1)
    if p>1:peers['other_cta_same_sm']=(a,b^(8//p))
    valid=np.ones(len(a),bool)
    for i,j in peers.values():valid&=(t[i,j,0]<=left)&(right<=t[i,j,-1])
    result=dict(median_ns=typical,all_anchors=int(anchors.sum()),comparable=int(valid.sum()))
    # Count a whole step only if BOTH endpoints lie inside the anchor.
    for key,(i,j) in peers.items():
        inside=t[i[valid],j[valid]]
        full=(inside[:,:-1]>=left[valid,None])&(inside[:,1:]<=right[valid,None])
        normal=full&(np.diff(inside)<=1.5*typical)
        count=normal.sum(axis=1)
        result[key]=dict(at_least_one=int((count>=1).sum()),at_least_two=int((count>=2).sum()),
                         completed=int(count.sum()))
    return result
def selftest():
    # Tiny clocks expanded to the expected dimensions. No throughput inference.
    p=2
    x=np.full((WARPS,129,4),POISON,'<u4')
    h=np.zeros((WARPS,129),'<u4')
    x[:,:,0]=100+np.arange(129)*30000
    x[:,:,1]=0
    x[:,:,2]=np.arange(WARPS)[:,None]//8+170
    x[:,:,3]=0
    x[:4,11:,0]+=360000
    rec,t,ids=validate(x,h,p,True)
    need(rec['eligible'],'basic')
    stat=relations(t,ids,p)
    need(stat['comparable']==4 and stat['within_cta']['at_least_one']==0 and
         stat['other_cta_same_sm']['at_least_two']==4,'independent slow intervals')
    x[0,2,2]+=1
    need(not validate(x,h,p,True)[0]['eligible'],'migration')
    x[0,2,2]-=1
    x[0,3,3]=1
    try:validate(x,h,p,True)
    except ValueError: pass
    else:raise RuntimeError('bad partial result accepted')
    x[:,1:-1]=POISON
    need(validate(x,h,8,False)[0]['eligible'],'endpoints')
if __name__=='__main__':
    selftest()
    print('Host telemetry classifier controls passed')

