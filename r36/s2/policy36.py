"""Scope-limited triage, no launch or device import. An absent arm has no speed."""
import math
from pathlib import Path
import hashlib,json
P=Path(__file__).resolve().parent
Q=('q0','q5','q16')
def need(x,msg):
    if not x:raise ValueError(msg)
def data(name,digest):
    src=(P/name).read_bytes()
    need(hashlib.sha256(src).hexdigest()==digest,'stale '+name)
    return json.loads(src)
PLAN=data('queue36.json','f80ed826561280b644c73693934a16514ae7596f84daa04c365cee0c6f7953ae')
N=PLAN['trial']['n']
MIN_NS=PLAN['trial']['min_event_ns']
RATIO=PLAN['advisory']['provisional_ratio']
LINE=PLAN['advisory']['reference_TOPS']
OPS=int(PLAN['trial']['ops_per_launch'])
def positive(x):
    return type(x) in (int,float) and math.isfinite(x) and x>0
def band(d):
    # Diagnostic only. A previous speed estimate is not needed for the joint experiment.
    if d is None:return 'no_pilot_required'
    need(positive(d),'invalid telemetry')
    match=[]
    for idx,k in enumerate(PLAN['q5_gate']['branches']):
        lower=d>k['lo'] or (k['lo_inclusive'] and d==k['lo'])
        upper=k['hi'] is None or d<k['hi'] or (k['hi_inclusive'] and d==k['hi'])
        if lower and upper:
            need(k['route']=='joint','speed filter forbidden')
            match.append(idx)
    need(len(match)==1,'ambiguous q16 band')
    return match[0]
def next_stage(*,covered,lease,layout,long_checks,prior_q16=None):
    """S3 calls this only after deduplication and readback. No numerical admission cut."""
    if covered is True:return 'use_matched_result'
    if covered is not False or lease is not True:return 'hold'
    if layout is False or long_checks is False:return 'abort_mismatch'
    if layout is not True:return 'layout_first'
    if long_checks is not True:return 'full_readback_first'
    return 'joint'
def models(m,d):
    need(positive(m) and positive(d),'endpoint')
    return dict(serial_at_observed_rates=1/(11/(16*m)+5/(16*d)),
                ideal_fixed_if_rates_hold=min(16*m/11,16*d/5),
                ideal_free_if_rates_hold=m+d,
                q16_diagnostic_band=band(d),
                omma_instructions_from_ops=m/5570.56,qmma_instructions_from_ops=d/2785.28,
                o_required_delta_pct=100*(2304.5/m-1),q_required_delta_pct=100*(1047.5/d-1))
def screen(rows):
    # For ordered, full-output-validated 12 x 2 x 3 observations only.
    base=dict(continuous=False,acceptance=None,H0=None,H1=None,calibrated_noise=False,
              relative_stop=None,independent_holdout=None,q5_wall_TOPS=None,physical_limit=None)
    if not any(x['tag']=='q5' for x in rows):
        return dict(base,state='missing_q5_not_failed')
    need(len(rows)==72,'incomplete screen')
    by={}
    for v in rows:
        j,side,tag=v['j'],v['side'],v['tag']
        need(type(j)==int and 0<=j<12 and type(side)==int and side in (0,1) and tag in Q,'identity')
        need(v.get('ok') is True and v['words']==4177920 and v['work']['ops']==OPS and v['n']==N
             and v['launches']==1,'screen scope')
        key=j,side,tag
        need(key not in by and all(type(v[k])==int and v[k]>=MIN_NS for k in ['wall_ns','event_ns']),
             'duplicate/short')
        by[key]=v
    for j in range(12):
        group=[by[j,s,k] for s in range(2) for k in Q]
        need(len({v['binding_sha256'] for v in group})==1,'unmatched input')
    need(len({v['binding_sha256'] for v in rows})==12,'repeated seed')
    out={}
    for timer in ('wall_ns','event_ns'):
        for side in (0,1):
            timing={arm:sum(by[i,side,arm][timer] for i in range(12)) for arm in Q}
            rate={arm:12*OPS/ns/1000 for arm,ns in timing.items()}
            m,d,x=rate['q0'],rate['q16'],rate['q5']
            theory=models(m,d)
            out[timer+'_'+str(side)]=dict(TOPS=rate,conditional=theory,
               q5_over_q0=x/m,q5_over_serial=x/theory['serial_at_observed_rates'],
               q5_wins=sum(by[j,side,'q0'][timer]>by[j,side,'q5'][timer] for j in range(12)),
               equiv_issue=x/5570.56,derived_omma_issue=x*(11/16)/5570.56,
               derived_qmma_issue=x*(10/16)/5570.56)
    low=all(x['q5_over_q0']<=RATIO for x in out.values())
    high=all(x['q5_over_q0']>RATIO for x in out.values())
    follow=[a for a in Q if all(x['TOPS'][a]>LINE for x in out.values())]
    borderline=[a for a in Q if any(x['TOPS'][a]>LINE for x in out.values()) and a not in follow]
    decision=('holdout_absolute' if follow else 'discordant' if borderline else
              'stop_implementation' if low else 'holdout_relative' if high else 'discordant')
    base.update(state=decision,relative_stop=low,absolute_recheck=follow,borderline=borderline,
                independent_holdout=decision.startswith('holdout'),
                q5_wall_TOPS=24*OPS/sum(v['wall_ns'] for v in rows if v['tag']=='q5')/1000,
                evidence=out)
    return base
def endpoint_consistency(*,duration_s,calls,p_end,p_ref,reference_hz,synced):
    """Use only for known endpoint-only counter calls and boundary-aligned 1Hz data."""
    ans=dict(consistent=None,actual_budget_pass=None,efficiency_pass=None)
    if (not positive(duration_s) or duration_s<20 or type(calls)!=int or calls!=2 or
        not positive(reference_hz) or reference_hz!=1 or synced is not True or
        not positive(p_end) or not positive(p_ref)):
        return dict(ans,state='pending_meter')
    ans.update(relative_deviation=abs(p_end-p_ref)/p_ref,
               consistent=abs(p_end-p_ref)<=0.05*p_ref,state='diagnostic_only')
    return ans
