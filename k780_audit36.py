"""CPU replay of the R36 q joint screen, per-launch validation and 1 Hz endpoint audit."""
import gzip,statistics,itertools,json,sys
from pathlib import Path
from k780_build36 import (binding,check,D,IM,Q,N,q,wire,fixture,policy,SUB,plan,QSEEDS,digest)
SEC=10**9
WORDS=4177920
OPS=70093866270720
LINE=2311.7824
RATIO=1.02244

def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def measure(w):
    a,b=w['a'],w['b']
    s=w['samples']
    check(w['calls']==2 and w['hz']==1 and len(s)==22 and b-a>=20*SEC,'meter scope')
    check(all(x['k']==j and x['limit']==400 and x['C']<70 and x['W']>0 and
              x['clock']>0 and not x['reasons']&(8|32|64|128) for j,x in enumerate(s)),'status')
    t=[x['at_ns'] for x in s]
    check(a<=t[0]<t[-1]<=b and all(v>u for u,v in zip(t,t[1:])),'time order')
    # Trapezoids between actual timestamps. Extend the two edge values only
    # across caller skew. Also record a trailing 1 s (right endpoint) estimate.
    def avg(k,right=False):
        y=[x[k] for x in s]
        inner=sum((v-u)*(y[i+1] if right else (y[i]+y[i+1])/2)
                  for i,(u,v) in enumerate(zip(t,t[1:])))
        return ((t[0]-a)*y[0]+(b-t[-1])*y[-1]+inner)/(b-a)
    jitter=max(abs(v-a-j*SEC) for j,v in enumerate(t))
    synced=max(jitter,b-t[-1])<=50_000_000
    dt=(b-a)/SEC
    joules=(w['mJ'][1]-w['mJ'][0])/1000
    end=joules/dt
    ref=avg('W')
    test=policy.endpoint_consistency(duration_s=dt,calls=2,p_end=end,p_ref=ref,
                                      reference_hz=w['hz'],synced=synced)
    return dict(**test,duration_s=dt,joules=joules,endpoint_W=end,integral_W=ref,
                trailing_W=avg('W',True),integrated_J=ref*dt,sm_MHz=avg('clock'),
                clock_range=[min(x['clock'] for x in s),max(x['clock'] for x in s)],
                avg_gpu_busy_pct=avg('util'),Cmax=max(x['C'] for x in s),
                jitter_ms=jitter/1e6,skew_ms=[(t[0]-a)/1e6,(b-t[-1])/1e6])

def validate_short(z,rebuild):
    check(z['completed'] and z['enabled'] and z['layout_pass'] and not z['q5_speed_veto'],'status')
    check(z['device']['limit']==400 and z['device']['sm']==170 and z['device']['max_warps']==48,'device')
    check(z['queue']==SUB['subset']['queue36.json'] and z['contracts']==SUB['subset']['contract36.json']
          and z['pins']==SUB['subset']['s3pins.json'],'pinned subset')
    for t,m in z['images'].items():
        check(all(m[k]==v for k,v in IM[t].items()) and m['resident_ctas']==3 and
              m['max_resident_warps']==12 and m['theoretical_occupancy']==.25,'image')
    p=z['plan']
    seeds=list(map(int,p['seeds']))
    check(len(seeds)==len(set(seeds))==14 and not set(seeds)&set(QSEEDS) and
          p['orders']==plan(seeds[:12]) and p['steady'][0]==p['steady'][1][::-1] and
          sorted(p['steady'][0])==sorted(Q),'design')
    check(p['layout']==SUB['layout'] and len(p['bindings'])==14,'fixtures')
    if rebuild:
        for s,w in zip([None]+seeds,[p['layout']]+p['bindings']):
            check(fixture(s)[0][1]['wire36']==w,'reference '+str(s))
    spec=[('layout',None,None,t) for t in q.PRE]
    spec+=[('full' if j<12 else 'steady_input',j,None,t) for j in range(14)
           for t in p['orders'][j%12][0]]
    spec+=[('joint',j,side,t) for j,ab in enumerate(p['orders']) for side,seq in enumerate(ab) for t in seq]
    check(len(z['checks'])==45 and len(z['rows'])==72,'count')
    previous=0
    for rec,key in zip(z['checks']+z['rows'],spec,strict=True):
        name,j,side,t=key
        check(tuple(rec[k] for k in ('phase','j','side','tag'))==key,'order')
        w=p['layout'] if j is None else p['bindings'][j]
        n=1 if j is None else N
        wire.verify_record(w,rec['inputs'],rec['expected'],n)
        check(rec['ok'] and rec['words']==WORDS and rec['errors']==0 and rec['canaries'] and
              rec['got']==[rec['expected']] and rec['binding_sha256']==w['binding_sha256'] and
              rec['work']==q.totals(t,n) and rec['cubin']==IM[t]['cubin_sha256'] and
              rec['launches']==1 and rec['n']==n,'short receipt')
        check(all(rec[k]['limit']==400 and rec[k]['C']<70 for k in
                  ('telemetry_before','telemetry_after')),'limit')
        if side is not None:
            check(previous<rec['begin_ns'] and rec['end_ns']-rec['begin_ns']==rec['wall_ns'],'wall')
            previous=rec['end_ns']
    score=policy.screen(z['rows'])
    check(z['score']==score,'screen decision')
    return score

def summarize(rows):
    out={}
    for t in Q:
        a=[v for v in rows if v['tag']==t]
        n=sum(x['launches'] for x in a)
        ns=sum(x['wall_ns'] for x in a)
        event=sum(x['event_ns'] for x in a)
        iw=q.totals(t,N)
        raw=(iw['omma']+iw['qmma'])*n
        out[t]=dict(launches=n,seconds=ns/SEC,wall_TOPS=n*OPS/ns/1000,event_TOPS=n*OPS/event/1000,
                    raw_per_ns_sm=raw/ns/170)
    m,x,h=[out[t]['wall_TOPS'] for t in Q]
    model=policy.models(m,h)
    serial=model['serial_at_observed_rates']
    out.update(q5_vs_q0_pct=100*(x/m-1),q5_vs_serial_pct=100*(x/serial-1),
               nominal_overlap_fraction=(1/serial-1/x)/min(11/(16*m),5/(16*h)),
               conditional=model)
    return out

def split_valid(x):
    # Re-derive allocation from the recorded byte count without trusting the summary.
    budget=x['initial_free_bytes']-4*2**30-64*2**20
    total=min(1200,budget//(WORDS*4+32768)//4*4)
    nw,nt=x['warm_slots'],x['timed_slots']
    check(x['status']=='complete' and x['remaining_bytes']>=4*2**30 and
          nw==80 and nt>=1024 and nw+nt==total==x['slots'] and
          0<x['warm_batches']*4<=nw and 0<x['launches']<=nt,'split capacity')

def audit(root,rebuild=True):
    stop=read(root/'end.json.gz')
    if stop.get('status')=='capture_incomplete':
        check(stop['all_done'] is False and stop['decision']=='RETEST_HELDOUT' and
              stop['assessed']=='RETEST_HELDOUT' and stop['performance_pass'] is None and
              stop['q5_TOPS'] is None,'invalid hold')
        return stop
    check(stop['status']=='complete' and stop['all_done'] is True,'capture not complete')
    binding()
    z=read(root/'q.json.gz')
    first=read(root/'manifest.json.gz')
    check(all(first[k]==z[k] for k in ('plan','images','queue','device','pins','contracts')),'manifest')
    score=validate_short(z,rebuild)
    short=summarize(z['rows'])
    long=[]
    results=[]
    passed=0
    last=z['rows'][-1]['end_ns']
    for side,order in enumerate(z['plan']['steady']):
        for t in order:
            j=side+12
            w=z['plan']['bindings'][j]
            x=read(root/('long_%d_%s.json.gz'%(side,t)))
            split_valid(x)
            a=x['blocks']
            k=x['warm_batches']
            count=x['batch']*len(a)
            check(x['n']==N and x['tag']==t and x['j']==j and x['side']==side and
                  x['binding_sha256']==w['binding_sha256'] and x['cubin']==IM[t]['cubin_sha256']
                  and x['work']==q.totals(t,N),'long identity')
            check(a[0][0]>last and 0<k<len(a) and a[k-1][1]-a[0][0]>=1.5*SEC and
                  all(v[0]<v[1] and v[2]>0 for v in a) and
                  all(b[0]>=c[1] for c,b in zip(a,a[1:])),'long order')
            check(x['batch']==4 and count<=x['slots'] and x['stride']==WORDS*4+32768 and
                  x['launches']==(len(a)-k)*4 and x['begin_ns']==a[k][0] and x['end_ns']==a[-1][1]
                  and x['wall_ns']==a[-1][1]-a[k][0]>=20*SEC and x['event_ns']==sum(b[2] for b in a[k:]),
                  'long times')
            last=a[-1][1]
            v=x['readback']
            check(v['ok'] and v['canary_pairs']==count and v['errors']==[0]*count and
                  v['words']==count*WORDS and v['expected']==w['output'],'long validity')
            pw=measure(x['meter'])
            check(abs(x['meter']['a']-a[k][0])<50_000_000 and
                  -10_000_000<=last-x['meter']['b']<1.2*SEC,'energy boundary')
            pw.update(begin_offset_ms=(x['meter']['a']-a[k][0])/1e6,end_offset_ms=(last-x['meter']['b'])/1e6)
            passed+=int(pw['consistent'] is True)
            iw=x['work']
            raw=(iw['omma']+iw['qmma'])*x['launches']
            results.append(dict(tag=t,side=side,launches=x['launches'],including_warm=count,
                      wall_s=x['wall_ns']/SEC,wall_TOPS=x['launches']*OPS/x['wall_ns']/1000,
                      event_TOPS=x['launches']*OPS/x['event_ns']/1000,power=pw,
                      estimated_raw_per_cycle_sm=raw/x['wall_ns']/170*1000/pw['sm_MHz'],
                      estimated_event_raw_per_cycle_sm=raw/x['event_ns']/170*1000/pw['sm_MHz']))
            long.append(x)
    check(stop['all_done'] and stop['finish']>last and stop['safety']['limit']==400,'end')
    steady=summarize(long)
    sides=[summarize([v for v in long if v['side']==side]) for side in (0,1)]
    for t in Q:
        a=[v for v in results if v['tag']==t]
        mean=lambda k:sum(v['power'][k]*v['power']['duration_s'] for v in a)/sum(v['power']['duration_s'] for v in a)
        rates=steady[t]
        rates.update(sm_MHz=mean('sm_MHz'),integral_W=mean('integral_W'),endpoint_W=mean('endpoint_W'),
                     busy_pct=mean('avg_gpu_busy_pct'),estimated_raw_per_cycle_sm=rates['raw_per_ns_sm']*1000/mean('sm_MHz'),
                     theoretical_warp_occupancy=z['images'][t]['theoretical_occupancy'],achieved_warp_occupancy=None)
    long_signal=[t for t in Q if all(v[t][timer]>LINE for v in sides for timer in ('wall_TOPS','event_TOPS'))]
    relative=all(v['q5'][timer]/v['q0'][timer]>RATIO for v in sides for timer in ('wall_TOPS','event_TOPS'))
    complete_stop=(score['state']=='stop_implementation' and
        all(v['q5'][timer]/v['q0'][timer]<=RATIO and max(v[t][timer] for t in Q)<=LINE
            for v in sides for timer in ('wall_TOPS','event_TOPS')))
    decision='stop_implementation' if complete_stop else ('independent_holdout' if
        (relative or long_signal or score['independent_holdout']) else 'discordant')
    n=117+sum(x['including_warm'] for x in results)
    return dict(assessed=decision,short=short,paired=score,continuous=steady,by_side=sides,
                windows=results,consistent=passed,long_signal=long_signal,relative_signal=relative,
                readbacks=n,words=n*WORDS,word_errors=0,charged_steady_launches=sum(v['launches'] for v in results),
                elapsed_s=stop['finish']/SEC,physical_limit=None,PRL_acceptance=None,FP4_acceptance=None,
                raw_sha256={p.name:digest(p.read_bytes()) for p in sorted(root.glob('*.json.gz'))})
if __name__=='__main__':
    doc=audit(D/'raw')
    if doc.get('status')=='capture_incomplete':
        print(doc['status'],doc['decision'],doc['reason'])
        raise SystemExit(3)
    out=D/'summary.json'
    body=json.dumps(doc,indent=2,allow_nan=False)+'\n'
    if out.exists():check(json.loads(out.read_bytes())==doc,'summary mismatch')
    else:
        with out.open('x',encoding='utf8',newline='\n') as f:f.write(body)
    print(doc['assessed'],doc['consistent'],doc['words'])
    for k in ('short','continuous'):print(k,doc[k])
