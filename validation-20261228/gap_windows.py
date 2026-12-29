"""Bound total separation of consecutive compute events over *any* trace interval.
An auxiliary comparison, never a duration verdict. All inequalities in ps.
"""
import sys,json,argparse,bisect
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import need,number,read,cut,sha,encode,save,NS,OPS,WORDS
PLAN='ad658c435d3d2250734267d402b2aa1fd2e966f4697a7de67195114da5f7dcb7'
def policy():
    path=root/'gap_plan.json'
    need(sha(path.read_bytes().replace(b'\r\n',b'\n'))==PLAN,'gap settings')
    return read(path)

def offsets(cases,p,model):
    """L and U enclose compute start and end. C is actual compute time.
    For i < j, off = S_j - E_i - sum_{i<h<j} C_h.
    If L_i <= S_i <= E_i <= U_i and k_i <= C_i <= K_i, then
      L_j - U_i - sum_{i<h<j} K_h <= off
      off <= U_j - L_i - sum_{i<=h<=j} k_h.
    Store four vectors so each bound only needs one subtraction.
    """
    need(model in p['event_permille'],'event model')
    guard=1000*p['host_slack_ns_per_stamp']
    extra=1000*p['event_add_ns']
    low=lambda x:max(0,x*(1000-model)-extra)
    high=lambda x:x*(1000+model)+extra
    early=0;small=big=0
    base_lo=[];end_lo=[];base_hi=[];end_hi=[]
    for ready,received,before,core,after in cases:
        need(all(number(x) for x in (ready,received,core,*before,*after)) and
             0<core<NS and before and after and max([*before,*after])<NS and
             ready<received<2000*NS,'bracket')
        left=1000*ready-guard+sum(low(x) for x in before)
        right=1000*received+guard-sum(low(x) for x in after)
        early=max(early,left)+low(core)
        need(early<=right,'inconsistent kernel envelopes')
        end_lo.append(left-big)
        base_hi.append(left-small)
        small+=low(core);big+=high(core)
        base_lo.append(right-big)
        end_hi.append(right-small)
    need(len(base_lo)>=2,'two compute intervals')
    return base_lo,end_lo,base_hi,end_hi

def longest(base,end,slope,sign):
    """Largest j-i>0 failing sign*((end[j]-base[i]) - slope*(j-i))>0.
    For increasing j, keep strict prefix maxima of signed, detrended starts.
    A binary lower_bound gives the earliest starting index still admissible.
    """
    prev=[];where=[];width=0
    for j,(b,e) in enumerate(zip(base,end,strict=True)):
        left=(b-j*slope)*sign;right=(e-j*slope)*sign
        if prev and prev[-1]>=right:
            i=where[bisect.bisect_left(prev,right)]
            width=max(width,j-i)
        if not prev or left>prev[-1]:
            where.append(j);prev.append(left)
    return width

def ranges(cases,p,q):
    a,b,c,d=offsets(cases,p,q)
    n=len(cases);lengths={}
    for w in p['widths']:
        if w>=n:continue
        lo=max(0,min(b[i+w]-a[i] for i in range(n-w)))
        hi=max(d[i+w]-c[i] for i in range(n-w))
        need(0<=lo<=hi,'extrema')
        lengths[str(w)]=[lo,hi]
    fails={str(u):[longest(a,b,u*10**6,1),longest(c,d,u*10**6,-1)] for u in p['threshold_us']}
    return dict(full_ps=[max(0,b[-1]-a[0]),d[-1]-c[0]],windows=lengths,exceptions=fails)

def analyze(cases,p):
    return {str(q):ranges(cases,p,q) for q in p['event_permille']}

def verify(stats):
    p=policy()
    need(stats['settings']==PLAN and stats['claim'] is None,'comparison only')
    old=read(root/'gpu_run.json')
    need(old['image']==p['image'] and old['times']==p['immediate_times'],'base identity')
    labels=('immediate','deferred')
    need(set(stats)==set(labels)|{'claim','settings'},'results')
    out={}
    for key in labels:
        x=stats[key];n=x['shots'];wall=x['elapsed_ns'];core=x['compute_ns']
        need(all(number(v) for v in (n,wall,core)) and 8192<n<=99744 and n%16==0 and
             p['duration_s']*NS<=wall<(p['duration_s']+3)*NS and 0<core<=wall and
             len(bytes.fromhex(x['source']))==32 and x['words']==n*WORDS and
             set(x['models'])==set(map(str,p['event_permille'])),'trace fields')
        if key=='immediate':
            need((n,wall,core,x['source'])==(old['n'],old['elapsed_ns'],old['aggregate_kernel_ns'],old['times']),'link')
        else:
            need(x['series']==p['deferred_series'] and x['original_ready'] is True and
                 all(len(bytes.fromhex(x[k]))==32 for k in ('archive','pilot','receipt')),'deferred evidence')
            m=x['monitor'];a,b=m['energy_mJ']
            need(all(number(v) for v in (a,b,m['peak_C'],m['samples'],m['max_query_gap_ns'])) and
                 m['limit_W']==400 and m['peak_C']<63 and 0<a<=b and
                 0<m['max_query_gap_ns']<=NS and m['samples']>=1800,'deferred sensors')
        out[key]={'wall_TOPS':n*OPS/(1000*wall),'event_TOPS':n*OPS/(1000*core)}
        prev=None
        for q in p['event_permille']:
            r=x['models'][str(q)]
            def bounds(pair):
                need(len(pair)==2 and all(number(v) for v in pair) and pair[0]<=pair[1]<=wall*1100,'bounds')
            bounds(r['full_ps'])
            need(set(r['windows'])==set(map(str,p['widths'])) and
                 set(r['exceptions'])==set(map(str,p['threshold_us'])),'axes')
            for w in p['widths']:
                lo,hi=r['windows'][str(w)]
                bounds([lo,hi])
                if prev:
                    l,h=prev['windows'][str(w)]
                    need(lo<=l<=h<=hi,'interval nesting')
            if prev:
                l,h=prev['full_ps']
                need(r['full_ps'][0]<=l<=h<=r['full_ps'][1],'full nesting')
            last=[0,n-1]
            for u in p['threshold_us']:
                i,j=r['exceptions'][str(u)]
                need(number(i) and number(j) and last[0]<=i<n and last[1]>=j and max(i,j)==n-1,'span')
                if prev:
                    a,b=prev['exceptions'][str(u)]
                    need(i>=a and j>=b,'comparability')
                for w,group in [(n-1,r['full_ps'])]+[(w,r['windows'][str(w)]) for w in p['widths']]:
                    k=u*w*10**6
                    need((i>=w or group[0]>k) and (j>=w or group[1]<k) and
                         (i!=w or group[0]<=k) and (j!=w or group[1]>=k),'extreme intervals')
                last=[i,j]
            prev=r
    ref=p['primary']
    compare={}
    for q in p['event_permille']:
        a,b=[stats[k]['models'][str(q)] for k in labels]
        sep={}
        for u in p['threshold_us']:
            x=a['exceptions'][str(u)][0]
            y=b['exceptions'][str(u)][1]
            limit=max(x,y)+1
            sep[str(u)]=limit if limit<min(stats[k]['shots'] for k in labels) else None
        compare[str(q)]=sep
    value=compare[str(ref['event_permille'])][str(ref['threshold_us'])]
    out.update(strict_separation=compare,primary=value is not None and value<=ref['min_transitions'],
               wall_gain_pct=100*(out['deferred']['wall_TOPS']/out['immediate']['wall_TOPS']-1))
    return out
def display(stats):
    result=verify(stats)
    n=stats['deferred']
    a,b=n['monitor']['energy_mJ'];dt=n['elapsed_ns']
    x=dict(whole_tops=result['deferred']['wall_TOPS'],events_tops=result['deferred']['event_TOPS'],
          rate_fraction=result['deferred']['wall_TOPS']/3352,shots=n['shots'],seconds=dt/NS,
          words=n['words'],goal_shots=(3352000*dt+OPS-1)//OPS,peak_C=n['monitor']['peak_C'],
          mean_W=[a*10**6/dt,b*10**6/dt],gate=bool(n['shots']*OPS>=3352000*dt))
    return dict(assumptions=policy()['primary'],result=result,late=x,
                models={k:stats[k]['models'] for k in ['immediate','deferred']})

if __name__=='__main__':
    target=root/'gap_comparison.json'
    report=verify(read(target))
    print(json.dumps(report,allow_nan=False,indent=2))
