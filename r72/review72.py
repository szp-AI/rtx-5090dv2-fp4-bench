"""Crossed timing review. Diagnostic timers never enter the performance decision."""
from pathlib import Path
from fractions import Fraction
import gzip,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shape72 as s,marks72 as mr,flow67,launch72
from shape72 import HERE,BASE,need,enc,sha,parse,labels,K,OPS,WORDS
def sources():
    return {f:sha((HERE/f).read_bytes()) for f in ['shape72.py','build72.py','launch72.py','marks72.py','review72.py']}
def contract():
    plan=s.schema()
    need((HERE/'plan72.json').read_bytes()==enc(plan)+b'\n','plan')
    snap=json.loads((HERE/'images72.json').read_bytes())
    need(snap['device'] is False and set(snap['images'])=={'q0','fused','flex'},'registration')
    for name,v in snap['images'].items():
        info=v['proof']
        need(flow67.verify(info['matrix'])==info['replay'] and info['replay']['chains']==16 and
             info['matrix']['registers']==v['reg'] and v['nt']==(384 if name=='fused' else 128),'matrix')
        need([q['mma'] for q in info['loops']]==[256,16] and info['stores']==(68 if name=='flex' else 64),'layout')
        if name=='q0':
            need(all(v[k]==plan['q0'][k] for k in ('image','reg','nt','source','ptx')),'binary')
        else:need(v['source']==plan['programs'][name],'program')
    return plan,snap
def caps(doc,snap):
    c=doc['device_capacity'];w=doc['active_blocks'];g=snap['images']
    need(set(c)==set(g) and set(w)==set(map(str,K)),'shapes')
    for tag,n in c.items():
        need(type(n) is int and 0<n*g[tag]['nt']<=1536 and n*g[tag]['nt']*g[tag]['reg']<=65536,'capacity')
    need(c['q0']==3 and c['fused']==1 and c['flex']==w['4'],'control capacity')
    for width in K:
        n=w[str(width)]
        need(type(n) is int and 0<n*width<=48 and n*width*32*g['flex']['reg']<=65536,'register capacity')
def validate(rows,plan):
    need(len(rows)==630,'row count')
    last=0;bad=0
    for r,a in zip(rows,launch72.jobs(plan),strict=True):
        keys='phase rep group index slot tag'.split()
        need(set(r)==set(keys+'words errors guard include_start begin_ns end_ns checked_ns wall_ns event_ns markers'.split()),'columns')
        need(all(type(x) is int for k,x in r.items() if k not in ('phase','tag','markers','guard')),'row type')
        need(tuple(r[k] for k in keys)==a,'order')
        need(r['words']==WORDS and r['guard'] is True and r['errors']==0,'output')
        p,b,e,f=[r[k] for k in ['include_start','begin_ns','end_ns','checked_ns']]
        need(last<p<b<e<f and p<90*10**9 and 0<r['event_ns']<1200*10**6 and 0<r['wall_ns']==e-b<1400*10**6,'duration')
        last=f
        if 999*r['event_ns']-2*10**6>1000*(e-b):bad+=1
        _,w,n,on=parse(r['tag'])
        mr.audit(r['markers'],n,on)
    return bad
def measures(v,ref,k):
    def duration(r):return r['checked_ns']-r['include_start'] if k=='checked' else r[k+'_ns']
    def summary(z):return sum(map(duration,z))
    t=summary(v);d=summary(ref)
    need(len(v)==len(ref) and [u['index'] for u in v]==[u['index'] for u in ref],'paired')
    ratios=[];wins=0
    for i in sorted(set(r['index'] for r in v)):
        num=summary([r for r in ref if r['index']==i]);den=summary([r for r in v if r['index']==i])
        wins+=int(num>den)
        ratios.append(Fraction(d-num,t-den))
    rate=Fraction(OPS*len(v),1000*t);rt=Fraction(d,t)
    return dict(n=len(v),ns=t,TOPS=float(rate),vs_q0=float(rt),faster=wins,leave_min=float(min(ratios)),
        above_screen=(rate>=Fraction('2311.7824') and rt>=Fraction('1.02244') and wins>=5 and min(ratios)>1))
def score(rows):
    data={t:[v for v in rows if v['tag']==t] for t in labels}
    results={};keep=[];timers={}
    for t,v in data.items():
        need(len(v)==42,'replications')
        def subset(vals,j):
            return vals if j==0 else [r for r in vals if r['rep']==j-1]
        results[t]={k:[measures(subset(v,i),subset(data['q0'],i),k) for i in range(4)]
                         for k in ['event','wall','checked']}
        if t!='q0' and t[0]!='m' and all(z['above_screen'] for k in ('event','wall') for z in results[t][k]):keep.append(t)
        if t.startswith('m'):
            valid=[r for r in v if r['markers']['usable']]
            balanced=[r for r in valid if r['markers']['distribution']==[[12//int(t[1:]),170]]]
            def timer(view):
                if not view:return None
                m=[r['markers'] for r in view]
                span=mr.stats([z['span'] for z in m])
                rate=mr.stats([z['cycles'][4]*1000000//z['elapsed_ns'][4] for z in m])
                diff=mr.stats([r['event_ns']-r['markers']['span'] for r in view])
                return dict(n=len(view),span_ns=span,weighted_kHz=rate,event_minus_span=diff,
                     launches_over_32ms=sum(r['wall_ns']>32000000 for r in view),
                     work_TOPS=OPS*len(view)/(1000*sum(r['wall_ns'] for r in view)))
            timers[t]=dict(usable=len(valid),balanced=timer(balanced),
                    other=timer([r for r in valid if r not in balanced]),unusable=len(v)-len(valid))
    return dict(scores=results,timers=timers,nominees=keep)
def review(doc):
    plan,snap=contract()
    need(set(doc)==set('complete rows sources plan images samples seen checkpoints rechecks client_checks verified_inputs final_check after_release end_ns device_capacity active_blocks'.split()),'schema')
    need(doc['complete'] is True and doc['sources']==sources() and doc['plan']==sha(enc(plan)) and
         doc['images']==sha(enc(snap)) and doc['verified_inputs']==18,'sources')
    caps(doc,snap)
    rows=doc['rows']
    extra=validate(rows,plan)
    import clients,review as r,power_interval as power
    counts=clients.sequence(doc)
    monitor=r.meter(doc,rows,first=42,required=('score',))
    need(all(v['W']>0 for z in doc['rechecks'] for v in z[3:]),'retry power')
    p=power.compare(doc['samples'],rows[0]['include_start'],rows[-1]['checked_ns'])
    active=doc['samples'][12:-1]
    gap=max(z['e1_ns']-x['e0_ns'] for x,z in zip(active,active[1:]))
    summary=score(rows[42:])
    suitable=extra==0 and gap<=10**9 and p['consistent'] is True
    return dict(launches=len(rows),words=len(rows)*WORDS,censuses=counts,monitor=monitor,energy=p,
         timing_eligible=suitable,event_excess=extra,internal_gap_ns=gap,capacity=doc['active_blocks'],
         promoted=summary['nominees'] if suitable else [],**summary,duration=None)
def evaluate(raw):
    src=gzip.decompress(raw);d=json.loads(src)
    need(enc(d)==src,'canonical')
    v=review(d);v['sha256']=sha(raw)
    return v
if __name__=='__main__':
    need(len(sys.argv)==2,'file')
    print(enc(evaluate(Path(sys.argv[1]).read_bytes())).decode())
