"""R39 observation audit. Only future instrumented captures share an origin."""
import hashlib,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CAPTURED='648d2d6dea994fb77557d731ccd0dbdb6bfeefae64801fed827d96579ae1a35a'
def need(ok,s):
    if not ok:raise ValueError(s)
def bind(obj):
    raw=json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
    return hashlib.sha256(raw).hexdigest()
def observation(doc):
    return bind([doc['samples'],doc['rechecks'],doc['seen']])
def historical(doc):
    # No lower bound on the retained tail proves coverage. This file contains
    # no measured offset between the two clock origins. Do not impute 12 s.
    s=doc['samples']
    need(len(s)==315 and observation(doc)==CAPTURED,'unbound historical observer')
    need(s[11][0]==12125 and s[-1][0]==107609,'published idle and final samples')
    return dict(scope='archived observer only',telemetry_matches_capture=True,
        sample_count=len(s),idle_sample_ms=s[11][0],last_ms=s[-1][0],
        window_end_ns=doc['windows'][-1]['stop_ns'],bracketed=None,continuous_exclusivity=None)
def trace_hash(doc,t):
    return bind([observation(doc),t['basis'],t['script'],t['origin_ns'],t['idle_done_ns'],t['spans'],
          [[w['start_ns'],w['stop_ns']] for w in doc['windows']]])
def same_clock(doc):
    t=doc['clock_trace']
    need(t['basis']=='perf_counter_ns' and t['script']==hashlib.sha256(
        (ROOT/'aligned_trial.py').read_bytes()).hexdigest(),'instrumentation')
    need(t['receipt']==trace_hash(doc,t),'trace changed')
    rows=t['spans']
    need(len(rows)==len(doc['samples'])>12,'trace size')
    prev=0;gap=0
    for i,(a,b) in enumerate(rows):
        need(type(a) is int and type(b) is int and 0<=prev<=a<b and b-a<2*10**9,'sample interval')
        # The observable sample time lies somewhere inside the interval.
        # The worst gap uses the previous start and the current end.
        dt=b-(rows[i-1][0] if i else 0)
        need(dt<2*10**9,'coverage gap')
        gap=max(gap,dt)
        prev=b
    base=t['origin_ns'];ready=t['idle_done_ns']
    need(type(base) is type(ready) is int and rows[11][1]<=ready<=base<=rows[12][0],'clock alignment')
    first=doc['windows'][0]['start_ns']+base
    last=doc['windows'][-1]['stop_ns']+base
    need(rows[11][1]<=first<last<=rows[-1][0],'run not bracketed')
    return dict(scope='common clock',sample_count=len(rows),bracketed=True,
         last_after_stop_ns=rows[-1][0]-last,worst_case_gap_ns=gap,continuous_exclusivity=None)
def inspect(doc):
    if 'clock_trace' in doc:
        need(observation(doc)!=CAPTURED,'historical times cannot be retrofitted')
        return same_clock(doc)
    return historical(doc)
def endpoints(runs,tags,mac):
    results={}
    for tag in tags:
        part=[w for w in runs if w['tag']==tag]
        n=sum(w['launches'] for w in part)
        wall=sum(w['stop_ns']-w['start_ns'] for w in part)
        verified=sum(w['batches'][-1][1]-w['start_ns'] for w in part)
        ev=sum(b[2] for w in part for b in w['batches'])
        need(0<ev<=verified<=wall and n>0,'event, verification and wall order')
        results[tag]=dict(launches=n,wall_ns=wall,verified_ns=verified,event_ns=ev,
             after_verified_ns=wall-verified,wall_TMACs=n*mac/(1000*wall),
             verified_TMACs=n*mac/(1000*verified),event_TMACs=n*mac/(1000*ev))
    return results
def diagnostics(doc,tags,mac):
    windows=doc['windows']
    a=endpoints(windows[:28],tags,mac)
    b=endpoints(windows[29::2],[tags[0],doc['winner']],mac)
    ranks={k:sorted(tags,key=lambda name:-a[name][k+'_TMACs']) for k in ['wall','verified','event']}
    return dict(screen=a,ranking=ranks,steady=b,
        after_verification_ranking_is_descriptive=True,original_selection=doc['winner'])
