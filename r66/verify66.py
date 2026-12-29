"""Recompute all public aggregates derivable from the released bands and polls."""
from pathlib import Path
from hashlib import sha256
from copy import deepcopy
import sys,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from q0proof import NS,WORDS,dump,require,policy_series
from ledger66 import replay,portable,decode,summarize
from bounds import review
def files():
    names=set()
    for line in (HERE/'SHA256SUMS').read_text('ascii').splitlines():
        sha,name=line.split('  ')
        path=HERE/name
        require(name==path.name and name not in names and not path.is_symlink() and
                sha256(path.read_bytes()).hexdigest()==sha,'package digest')
        names.add(name)
    require(names=={p.name for p in HERE.iterdir() if p.is_file()}-{'SHA256SUMS'},'file list')
def check(folder):
    x=review(folder)
    data=(folder/'summary.json').read_bytes();q=json.loads(data);n=x['shots']
    require(data==dump(q)+b'\n' and q['mode']==x['mode'] and not q['device_logs_certified'],'scope')
    require(q['control_words']==WORDS*10 and q['receipts']==dict(checked_words=n*WORDS,controls_separate=True,
        matched_batches=n//16,matched_shot_pairs=n,precommitted=172160,unique_inputs=n,unique_outputs=n),'claims')
    require(q['monitor']['checkpoints']==n+27,'guard count')
    for h in (q['timings_sha256'],q['receipt_sha256']):
        require(len(h)==64 and bytes.fromhex(h).hex()==h,'binding length')
    m=replay(folder,q,x)
    if x['mode']=='duration':
        require(q['monitor']['clocks'] and q['monitor']['paired_queries'] and m['guards_observed'] and
            m['outer']['enough_coverage'] and m['outer']['consistent'] and x['elapsed_ns']>=1800*NS,'coverage')
    return dict(mode=x['mode'],launches=n,words=x['words'],full_TOPS=x['full_TOPS'],event_TOPS=x['event_TOPS'],
        interior=m['interior'],bit4=m['software_flag'],upper_ns=x['host_bound']['maximum_goal_ns'])
def tests():
    field={'rc':[0]*4,'types':[3]*4,'us':[0,1,1000001,1000002],'ns':[0,0,0,0]}
    slots=[[1000,1200],[2000,2100],[1000002000,1000002100],[1000003000,1000003300]]
    def snap(q):return policy_series(dict(sw_power=q,sw_thermal=field),slots)['sw_power']
    require(snap(field)['outer_ns']==0 and snap(dict(types=[None]*4,rc=[3]*4))==dict(status='unavailable'),'absent')
    require(snap(dict(field,ns=[0,1,990000001,990000001]))['inner_ns']==990000000,'positive')
    for q in [dict(field,us=[0,-1,1000001,1000002]),dict(field,ns=[0,0,1,0]),
              dict(field,us=[0,1,900000,1000002]),dict(field,ns=[0,0,0,1100000000])]:
        require(snap(q)['status']=='inconsistent','counter test')
    def rejected(fn):
        try:fn()
        except (ValueError,KeyError,TypeError,IndexError):return
        raise ValueError('unnoticed change')
    for q in [dict(field,rc=[0,0,1,0]),dict(field,types=[3]*3),dict(field,ns=[False]*4),
              dict(field,us=[2]*4),dict(field,ns=[0,0,0,2**53])]:
        rejected(lambda:snap(q))
    from ledger66 import validate_spacing
    probe=dict(first_missing=1,second_missing=1,reads=8,max_ns=100000000)
    policy=dict(delayed_ns=91000000,exceptions=[[2,1,0,3000000],[4,2,91000000,95000000]],continuous=True)
    validate_spacing(policy,probe)
    for pos in [1,2,3,8]:
        bad=deepcopy(policy);bad['exceptions'][1][0]=pos
        rejected(lambda:validate_spacing(bad,probe))
    for col,value in [(1,0),(1,3),(2,80000000),(2,98000000),(3,90000000),(3,120000000)]:
        bad=deepcopy(policy);bad['exceptions'][1][col]=value
        rejected(lambda:validate_spacing(bad,probe))
    vals=[[250000000,50,20,100,365000,i*91250,51,2700,100,4,0,400,400] for i in range(537)]
    reads=decode(vals)
    require(portable(reads)==vals,'round trip')
    start=reads[13]['start_ns']+10**7
    z,bins=summarize(reads,start,120*NS+60000000,13,493)
    require(z['outer']['consistent'] and z['software_flag']==z['flagged_lower']==480 and
            [b['n'] for b in bins]==[240,240,0] and bins[2]['uW_if_monotone'] is None,'two minutes')
    for col,value in [(0,0),(1,-1),(2,False),(3,NS),(4,0),(5,2),(6,63),(7,10001),
                      (8,101),(9,8),(10,True),(11,390),(12,410)]:
        d=deepcopy(vals);d[68][col]=value
        rejected(lambda:decode(d))
    print('Synthetic counter brackets and 13 meter columns checked.')
if __name__=='__main__':
    if sys.argv[1:]==['--test']:tests()
    else:
        if len(sys.argv)==1:files()
        print(dump(check(Path(sys.argv[1]) if len(sys.argv)==2 else HERE)).decode('ascii'))
