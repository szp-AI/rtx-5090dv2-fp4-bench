"""Check the full queue, independent vote, ordered output receipts and every moving interval."""
from pathlib import Path
from collections import Counter
from bisect import bisect_left
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import route107 as r, fresh107 as f, review74 as a
from fresh107 import HERE,ROOT,NS,SECONDS,TARGET,W,OPS,N,need,sha,enc,old,PERIODS
from review74 import nat,rate,floor_req,stats
SECONDS_LIST=(1,10,60,300,900,1800)
SOURCES=('fresh107.py','decode107.py','route107.py','audit107.py','driver107.py','run107.py')
def sources():
    return {k:sha((HERE/k).read_bytes()) for k in SOURCES}
def policy():
    index=json.loads((HERE/'decks107.json').read_bytes())
    need(index['distinct_input']==index['distinct_output']==4*f.L and index['full_shots']==2*f.L
         and index['comparison']==old.HASHES and index['device'] is False,'references')
    numerical=[]
    for side,key in enumerate('ab'):
        item=index['decks'][side]
        plan=item['plan']
        need(f.validate_plan(plan).hex()==item['context'],'header')
        proof=(HERE/('physical107'+key+'.json')).read_bytes()
        cert=dict(scope='synthetic_cpu_only',r88=f.R88,reader=sha((HERE/'decode107.py').read_bytes()),
          encoder=old.PLANS[0]['native_binary'],manifest=item['manifest'],context=item['context'],faults=499,
          direct=[0,31,32,1055,1056,43039,86079],shots=f.L,words=f.L*W,terms=f.L*W*128,groups=f.L//N,
          panels=f.L*510,mask_count_each=f.L*510*128*16//6,device=False)
        need(enc(cert)+b'\n'==proof,'physical data')
        numerical.append(sha(proof))
    return dict(sources=sources(),kernels=sha(enc(r.supported())),previous={str(k):v for k,v in r.LOCKS.items()},
        baseline=f.audit.R74,reader=f.R88,physical=numerical,decks=sha(enc(index)+b'\n'),periods=PERIODS,
        timings='late',seconds=SECONDS,max_extra_ns=3*NS,W=W,OPS=OPS,goal=TARGET,max_gap_ns=NS,
        windows_seconds=SECONDS_LIST,minimum_wall_pilot_TOPS='2311.7824',rank='max of 3 totals, wall, launches, study, tag',
        min_exact=floor_req(SECONDS*NS),min_grouped=N*((floor_req(SECONDS*NS)+N-1)//N),group=N,blocks_in_flight=f.FLIGHT)
def load_policy():
    q=policy()
    b=(HERE/'policy107.json').read_bytes()
    need(b==enc(q)+b'\n' and sha((HERE/'decks107.json').read_bytes())==q['decks'],'changed policy')
    return sha(b)
def windows(times,elapsed,width):
    # [s,s+width) includes x on integer nanosecond origins from x-width+1 to x.
    last=elapsed-width
    need(nat(last) and width>0 and times and 0<=times[0]<=times[-1]<elapsed,'window')
    events=Counter({0:0,last+1:0});prev=-1
    for v in times:
        need(nat(v) and v>=prev,'completion order');prev=v
        lo=max(0,v-width+1);hi=min(last,v)
        if lo<=hi:events[lo]+=1;events[hi+1]-=1
    seq=sorted(events);pos={};freq=Counter();n=0
    for i,j in zip(seq,seq[1:]):
        n+=events[i];need(n>=0,'count')
        pos.setdefault(n,i);freq[n]+=j-i
    need(n+events[last+1]==0 and sum(freq.values())==last+1,'time accounting')
    low=min(freq);high=max(freq);required=floor_req(width)
    for q in (low,high):
        x=pos[q];need(bisect_left(times,x+width)-bisect_left(times,x)==q,'window endpoints')
    return dict(width_ns=width,origins=last+1,required=required,smallest=low,largest=high,
        first_min_ns=pos[low],first_max_ns=pos[high],min_TOPS=rate(low,width),max_TOPS=rate(high,width),
        at_goal=sum(v for k,v in freq.items() if k>=required),distribution=sorted([k,v] for k,v in freq.items()))
def boundaries(v,mode):
    rows=v['rows'];n=len(rows);t=v['decisions']
    left=v['start_ns'];elapsed=v['end_ns']-left
    lo,hi=PERIODS[mode];cap=(hi-lo)*2
    need(0<n<=cap and n%N==0 and len(t)==n//N+1,'closed groups')
    for i,x in enumerate(t):
        before=rows[i*N-1][3] if i else v['boot_ns']
        after=rows[i*N][0] if i*N<n else rows[-1][4]
        need(nat(x) and before<=x<=after,'decision time')
    if mode=='duration':
        need(t[-2]-left<SECONDS*NS<=t[-1]-left and SECONDS*NS<=elapsed<(SECONDS+3)*NS,'continuous clock')
    else:need(n==cap and 0<elapsed<90*NS,'fixed length')
def check(doc,records,decision,series,previous=None,simulated=False):
    mode=doc['mode'];host=mode=='rehearsal';long=mode=='duration'
    need(mode in PERIODS and not (host and simulated),'scope')
    kind='host' if host else 'synthetic_timing' if simulated else 'device'
    columns='mode kind tag series negative complete pilot segment selection launches blocks'.split()
    if not host:columns+=' samples seen final_check after_release end_ns rechecks client_checks checkpoints paired_queries'.split()
    need(set(doc)==set(columns) and doc['complete'] is True and doc['tag']=='late' and doc['kind']==kind
         and type(doc['negative']) is int and doc['negative']==26 and doc['series']==series,'run type')
    need(enc(doc['selection'])==enc(decision) and (decision is None)==host,'evidence')
    if long:
        need(previous is not None and previous['mode']=='pilot' and previous['qualified'] is True and
             previous['kind']==kind and previous['series']==series and previous['selection']==sha(enc(decision)) and
             previous['source']==doc['pilot'],'matched pilot')
    else:need(previous is None and doc['pilot'] is None,'unexpected prerequisite')
    v=doc['segment'];rows=v['rows'];n=len(rows)
    need(set(v)==set('start_ns boot_ns drain_ns close_ns end_ns units words errors guards record_hash rows page_hashes decisions'.split()),'fields')
    need(v['guards'] is True and all(nat(v[k]) for k in ('units','words','errors')) and v['errors']==0 and
        v['units']==n and v['words']==n*W,'volume')
    entry=None if host else decision['selected']
    need(host or entry is not None,'no advancing candidate')
    launches=0 if host else n*len(entry['executable']['args'])
    need(nat(doc['launches']) and doc['launches']==launches and nat(doc['blocks']) and
        doc['blocks']==(0 if host else entry['blocks']),'invocations or residency')
    times=[v[k+'_ns'] for k in ('start','boot','drain','close','end')]
    a.validate(rows,times,True,host)
    boundaries(v,mode)
    group=records[:n//N]
    need(len(group)==n//N and all(len(x)==N*104 for x in group) and [sha(x) for x in group]==v['page_hashes']
        and sha(b''.join(group))==v['record_hash'],'receipts')
    elapsed=times[-1]-times[0]
    report=dict(kind=kind,mode=mode,series=series,selection=sha(enc(decision)),shots=n,words=n*W,ns=elapsed,
        launches=launches,blocks=doc['blocks'],record=v['record_hash'],pilot=doc['pilot'],ready=False,
        qualified=None,duration_pass=None,all_1800s=None)
    if host:return report
    meter=a.guard(doc,v)
    energy=meter['energy']
    ready=energy['consistent'] is True and energy['enough_coverage'] is True and meter['max_gap_ns']<=NS
    core=sum(x[10] for x in rows)
    report.update(ready=ready,monitor=meter,wall_TOPS=rate(n,elapsed),event_TOPS=rate(n,core),
        required=floor_req(elapsed),event_ns=core,ops=str(n*OPS),stages=[stats([x[i] for x in rows]) for i in range(8,14)])
    if long:
        positions=[x[7]-times[0] for x in rows]
        table=[windows(positions,elapsed,k*NS) for k in SECONDS_LIST]
        report.update(duration_pass=ready and n>=floor_req(elapsed),windows=table,
            all_1800s=ready and table[-1]['smallest']>=table[-1]['required'])
    else:report['qualified']=ready and n*OPS*10>23117824*elapsed
    return report
def evaluate(blob,plans,raw,decision,series,previous=None):
    b=gzip.decompress(blob);doc=json.loads(b)
    need(enc(doc)==b,'canonical bytes')
    _,_,records=f.assemble(plans,raw,doc['mode'])
    result=check(doc,records,decision,series,previous)
    result['source']=sha(blob)
    return result
if __name__=='__main__':
    need(sys.argv[1:] in (['--write'],['--verify']),'policy mode')
    if sys.argv[1]=='--write':
        with (HERE/'policy107.json').open('xb') as out:out.write(enc(policy())+b'\n')
    print('Locked policy',load_policy())
