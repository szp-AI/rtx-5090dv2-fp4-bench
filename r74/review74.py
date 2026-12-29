"""Recompute the interval, eligible work and fixed-grid moving windows."""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import gzip,sys,json,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan74 as p
from plan74 import NS,N,W,D,FLIGHT,TARGET,OPS,SECONDS,need,enc,hexof,HERE
def nat(n):return type(n) is int and 0<=n<2**53
def rate(n,dt):return float(F(OPS*n,1000*dt))
def floor_req(dt):return (1000*TARGET*dt+OPS-1)//OPS
def stats(xs):
    v=sorted(xs);k=len(v);need(k>0,'empty series')
    return [k,v[0],v[(k-1)//2]+v[k//2],v[-1],sum(v)]
def validate(rows,stamps,late,host):
    begin,boot,drain,close,end=stamps
    need(all(nat(t) for t in stamps) and 0<begin<boot<drain<=close<=end<(SECONDS+40)*NS,'work scope')
    old=boot;download=boot;receive=boot;compare=boot;signed=boot
    fence=[0,0,0]
    for i,row in enumerate(rows):
        need(len(row)==14 and all(nat(x) for x in row),'values')
        a,b,c,r,z,h,y,j,u,p,v,t,w,span=row
        need(old<=a<b<=c<=r<=h<=y<=j<=drain and c<=z<=h,'clock order')
        need(download<=z and compare<=h and signed<=j,'reader order')
        if i>=D:need(rows[i-D][7]<=a,'overwrite')
        if i>=FLIGHT:need(rows[i-FLIGHT][6]<=a,'download cap')
        if i+FLIGHT<=len(rows):need(rows[i+FLIGHT-1][3]<=h,'queue depth')
        if late:
            if i+1<len(rows):need(rows[i+1][2]<=z<=rows[i+1][3],'postponed')
            else:need(r<=z<=rows[max(0,i-2)][5],'tail read')
        else:need(z<=r,'immediate')
        if host:
            need(not any(row[8:]),'host-only')
        else:
            need(min(u,v,w)>0 and 0<span<NS and max(u,p,v,t,w)<NS,'event duration')
            need(abs(u+p+v+t+w-span)<=6000 and span*999<=1000*(h-b)+2*10**6,'clock spread')
            for q,dt in enumerate((u,v,w)):
                ready=b*1000 if not q else fence[q-1]
                fence[q]=max(ready,fence[q])+max(0,999*dt-2*10**6)
            need(fence[2]<=1000*h,'overlap')
        old=r;download=z;receive=h;compare=y;signed=j
    need(rows[-1][7]<=drain and receive<close,'final receipt')

def guard(doc,part):
    import review as review61,clients,power_interval,paired74
    from observer import verify_sample
    m=doc['samples'];cp=doc['checkpoints']
    need(doc['seen'] is doc['final_check'] is doc['after_release'] is True and
         m[0]['delta_mJ']==0 and m[-1]['sample_ns']<=doc['end_ns']<(SECONDS+45)*NS,'guard span')
    need(len(cp)==16+part['units'],'checkpoints')
    for k,v in enumerate(m):
        need(set(v)==set('start_ns e0_ns e1_ns sample_ns delta_mJ W limit enforced C clock util flags compute external new_mixed retry_bad'.split()),'sample')
        need(all(type(x) in (float,int) and math.isfinite(x) and x>=0 for x in v.values()),'values')
        need(all(nat(v[h]) for h in 'start_ns e0_ns e1_ns sample_ns delta_mJ C clock util flags new_mixed retry_bad'.split()),'type')
        verify_sample(v)
        need(v['compute']<=v['external'] and v['util']<=100 and v['W']>0,'measurement')
        if k<12:
            need(v['W']<170 and v['util']<25 and v['C']<60,'idle')
            if k:need(v['start_ns']>=m[k-1]['sample_ns']+990000000,'idle time')
        if k>=4:need(min(t['external'] for t in m[k-4:k+1])<15,'external load')
    need(m[11]['start_ns']>=11900000000,'idle length')
    checks=clients.sequence(doc)
    values=review61.retries(m,doc['rechecks'])
    need(all(x['W']>0 for x in values),'power')
    point=cursor=prior=0;last=-NS
    def step(force,left,right):
        nonlocal point,cursor,prior,last
        lo,ix=cp[point];point+=1
        need(nat(lo) and type(ix) is int and prior<=lo,'checkpoint')
        due=force or lo-last>=205000000
        need(ix==(cursor if due else -1),'due')
        if due:
            row=m[cursor];cursor+=1
            need(row['start_ns']==lo,'monitor timestamp')
            prior=row['sample_ns'];last=lo
        else:prior=lo
        need(left<=lo<=prior<=right,'placement')
    for i in range(12):step(True,0,part['start_ns'])
    step(True,0,part['start_ns'])
    a=part['boot_ns']
    for j,row in enumerate(part['rows']):
        if j%N==0:a=part['decisions'][j//N]
        step(False,a,row[0])
        if j>=FLIGHT:need(prior<=part['rows'][j-FLIGHT][5],'census ordering')
        a=row[3]
    step(True,part['close_ns'],part['end_ns'])
    for i in range(2):step(True,part['end_ns'],doc['end_ns'])
    need(cursor==len(m) and point==len(cp),'monitor coverage')
    left=part['start_ns'];right=part['end_ns']
    focus=[v for v in m if left<=v['start_ns'] and v['sample_ns']<=right]
    energy=power_interval.compare(m,left,right)
    gap=max(y['e1_ns']-x['e0_ns'] for x,y in zip(m[12:-2],m[13:-1]))
    return dict(observations=len(m),within=len(focus),flags4=sum(bool(z['flags']&4) for z in focus),
        energy=energy,max_gap_ns=gap,dual=paired74.verify(doc),rechecks=len(doc['rechecks']),checks=checks,
        max_C=max(z['C'] for z in values),max_W=max(z['W'] for z in values),
        clocks=stats([z['clock'] for z in focus]),max_external=max(z['external'] for z in values),
        max_compute=max(z['compute'] for z in values))
def window(values,dt,width_ms):
    # Job is complete when the ordered writer produces its receipt.
    # A start m (integer milliseconds) accepts t exactly when m <= t/ms < m+width.
    stop=dt//10**6-width_ms
    need(stop>=0,'window too long')
    delta=Counter({0:0,stop+1:0})
    for x in values:
        t=x//10**6
        first=max(0,t-width_ms+1);last=min(t,stop)
        if first<=last:
            delta[first]+=1;delta[last+1]-=1
    events=sorted(delta)
    counted=0;hist=Counter();positions={}
    for a,b in zip(events,events[1:]):
        counted+=delta[a]
        need(counted>=0,'negative job count')
        hist[counted]+=b-a
        positions.setdefault(counted,a)
    need(counted+delta[stop+1]==0 and sum(hist.values())==stop+1,'coverage')
    low=min(hist);high=max(hist);span=width_ms*10**6
    hit=floor_req(span)
    return dict(width_ms=width_ms,starts=stop+1,smallest=low,largest=high,
        earliest_min=positions[low],earliest_max=positions[high],min_TOPS=rate(low,span),
        max_TOPS=rate(high,span),required=hit,at_target=sum(n for k,n in hist.items() if k>=hit),
        counts=[list(z) for z in sorted(hist.items())])
def boundaries(segment,mode):
    r=segment['rows'];n=len(r);t=segment['decisions']
    left=segment['start_ns'];elapsed=segment['end_ns']-left
    need(n%N==0 and n>0 and len(t)==n//N+1,'full groups')
    for i,v in enumerate(t):
        lo=r[i*N-1][3] if i else segment['boot_ns']
        hi=r[i*N][0] if i*N<n else r[-1][4]
        need(nat(v) and lo<=v<=hi,'time decision')
    cap=len(p.positions(mode))
    if mode=='duration':
        need(n<=cap and t[-2]-left<SECONDS*NS<=t[-1]-left and
             SECONDS*NS<=elapsed<(SECONDS+3)*NS,'duration boundary')
    else:need(n==cap and 0<elapsed<90*NS,'fixed trial')
def check(doc,expected):
    mode=doc['mode'];host=mode=='rehearsal';timed=mode=='duration'
    choice=p.choose();policy=p.rule(choice)
    need(enc(policy)+b'\n'==(HERE/'policy74.json').read_bytes(),'sealed plan')
    need(doc['series']==hexof(enc(policy)) and doc['tag']==choice['candidate'],'schedule')
    columns='mode kind tag series negative complete pilot segment'.split()
    if not host:columns+='samples seen final_check after_release end_ns rechecks client_checks checkpoints paired_queries'.split()
    need(set(doc)==set(columns) and doc['complete'] is True and doc['negative']==26 and
        doc['kind']==('host' if host else 'device'),'measurement')
    if timed:need(type(doc['pilot']) is str and len(bytes.fromhex(doc['pilot']))==32,'prerequisite')
    else:need(doc['pilot'] is None,'unused pilot')
    v=doc['segment'];rows=v['rows'];n=len(rows)
    need(set(v)==set('start_ns boot_ns drain_ns close_ns end_ns units words errors guards record_hash rows page_hashes decisions'.split()),'fields')
    need(v['guards'] is True and type(v['errors']) is int and v['errors']==0 and v['units']==n and v['words']==n*W,'words')
    ts=[v[k+'_ns'] for k in ['start','boot','drain','close','end']]
    validate(rows,ts,True,host);boundaries(v,mode)
    pages=expected[:n//N]
    need(len(pages)==n//N and all(len(t)==N*104 for t in pages),'receipt count')
    need([hexof(x) for x in pages]==v['page_hashes'] and v['record_hash']==hexof(b''.join(pages)),'receipts')
    elapsed=ts[-1]-ts[0]
    summary=dict(mode=mode,tag=doc['tag'],shots=n,words=n*W,ns=elapsed,record=v['record_hash'],
         groups=n//N,pilot=doc['pilot'],duration_pass=None,ready=False)
    if host:return summary
    meter=guard(doc,v);m=meter['energy']
    complete=m['consistent'] is True and m['enough_coverage'] is True and meter['max_gap_ns']<=policy['max_gap_ns']
    core=sum(x[10] for x in rows)
    positions=[r[7]-ts[0] for r in rows]
    gaps=[y[5]-x[5]-y[10] for x,y in zip(rows,rows[1:])]
    summary.update(ready=complete,wall_TOPS=rate(n,elapsed),kernel_TOPS=rate(n,core),event_ns=core,
         monitor=meter,required=floor_req(elapsed),startup_ns=ts[1]-ts[0],close_ns=ts[-1]-ts[2],
         gaps=stats(gaps),completions_before_1800=sum(k<SECONDS*NS for k in positions),
         stages=[stats([x[i] for x in rows]) for i in range(8,14)])
    if timed:
        summary['windows']=[window(positions,elapsed,k) for k in policy['windows_ms']]
        summary['duration_pass']=complete and n>=floor_req(elapsed)
    return summary
def evaluate(raw,manifests):
    b=gzip.decompress(raw);doc=json.loads(b);need(enc(doc)==b,'canonical capture')
    _,pages=p.receipts(manifests,doc['mode'])
    ans=check(doc,pages);ans['source']=hexof(raw)
    return ans
if __name__=='__main__':
    need(len(sys.argv)==4,'run and references')
    print(enc(evaluate(Path(sys.argv[1]).read_bytes(),p.manifests(sys.argv[2:]))).decode())
