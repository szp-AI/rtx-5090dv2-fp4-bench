"""Offline replay of paired batches. Default operation checks the frozen plan."""
from pathlib import Path
import json,sys,gzip,math
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import protocol as p
from protocol import need,sha
from observer import verify_sample
def frozen():
    raw=p.locked(root/'host.json',p.RECEIPT)
    doc=json.loads(raw)
    arms=p.prepared();seeds=doc['inputs']['seeds']
    need(doc['arms']==arms and not doc['device_run'] and not doc['inputs']['device_run'],'host')
    need(p.plan(arms,seeds)==doc['schedule'],'schedule')
    need(len(doc['schedule'])==100 and sum(row[-1] for row in doc['schedule'])==340,'volume')
    need(len(doc['inputs']['samples'])==9 and len({r['output_sha256'] for r in doc['inputs']['samples']})==9,'sets')
    for i,q in enumerate(doc['inputs']['samples']):
        need(q['errors']==0 and q['rounds']==(p.FULL if i else 1) and q['words']==p.WORDS,'host output')
    need(len({t[1] for t in doc['schedule'] if t[0]=='holdout'})==6,'holdout')
    return doc
def checkpoints(d,rows,required):
    cp=d['checkpoints'];m=d['samples']
    need(len(cp)==13+2*len(rows)+2,'checkpoint count')
    stamp=-1;prior=-1;cursor=0
    by_phase={r['phase']:0 for r in rows}
    for i,(a,idx) in enumerate(cp):
        need(type(a) is type(idx) is int and a>=prior,'checkpoint time')
        forced=i<13 or i>=13+2*len(rows)
        due=forced or a-stamp>=205_000_000
        need(idx==(cursor if due else -1),'checkpoint decision')
        exit_ns=a
        if due:
            need(cursor<len(m) and m[cursor]['start_ns']==a,'missing sample')
            exit_ns=m[cursor]['sample_ns']
            cursor+=1
            stamp=a
        if not forced:
            batch,post=divmod(i-13,2)
            r=rows[batch]
            left,right=(r['end_ns'],r['checked_ns']) if post else (r['include_start'],r['begin_ns'])
            need(left<=a<=exit_ns<=right,'checkpoint position')
            by_phase[r['phase']]+=int(due)
        prior=exit_ns
    need(cursor==len(m) and all(by_phase[k]>0 for k in required),'active coverage')
    return by_phase
def positions(rows,pick):
    expected={pick,'q0','q0_repeat'}
    subset=[x for x in rows if x['phase']=='holdout']
    groups={}
    for side in [0,1]:
        target=[v for v in subset if v['side']==side]
        for t in range(3):
            chunk=target[t::3]
            need(len(chunk)==len({v['index'] for v in chunk})==6,'placement')
            parts={k:[v for v in chunk if v['tag']==k] for k in expected}
            need(all(len(v)==2 for v in parts.values()),'balance')
            record={}
            for clock in p.TIMERS:
                rates={k:p.speed(v,clock) for k,v in parts.items()}
                z=rates[pick];q=rates['q0'];dup=rates['q0_repeat']
                record[clock]=dict(picked_ratio=float(z/q),repeat_ratio=float(dup/q),
                    above_both=z>max(q,dup),relative_line=z>q*p.Fraction(25561,25000))
            groups[str(side)+'-'+str(t+1)]=record
    return groups
def exact_fields(x,keys):
    need(all(type(x[k]) is int and 0<=x[k]<2**53 for k in keys) and x['clock']<100000,'integer sensor fields')
def retries(samples,records):
    need([v[0] for v in records]==[i for i,z in enumerate(samples) if z['retry_bad']],'recheck index')
    readouts=list(samples)
    for j,delay,num,initial,final in records:
        z=samples[j]
        need(all(type(v) is int for v in [j,delay,num]) and 0<j<len(samples)
             and 88_000_000<=delay<350_000_000 and num==z['retry_bad']>0,'recheck')
        common='W limit enforced C util clock flags'.split()
        spans='census0_ns census1_ns power0_ns power1_ns'.split()
        loads='compute external new_mixed'.split()
        for v in (initial,final):
            need(set(v)==set(common+spans+loads) and all(type(x) in (float,int) and math.isfinite(x) and x>=0 for x in v.values()),'recheck fields')
            exact_fields(v,spans+['C','util','clock','flags','new_mixed'])
            verify_sample(v)
            need(v['compute']<=v['external'] and v['W']<2000 and v['util']<=100 and
                 v['census0_ns']<=v['census1_ns']<=v['power0_ns']<=v['power1_ns'],'recheck order')
            if j<12:need(v['C']<60 and v['W']<170 and v['util']<25,'recheck idle')
        need(z['start_ns']==initial['census0_ns'] and initial['power1_ns']+delay<=final['census0_ns'] and
            final['census1_ns']<=z['e0_ns']<=z['e1_ns']<=final['power0_ns']<=final['power1_ns']<=z['sample_ns'],'recheck clocks')
        need(all(z[k]==final[k] for k in common) and all(z[k]==max(initial[k],final[k]) for k in loads),'recheck aggregation')
        readouts.append(initial)
    return readouts
def meter(d,rows,first=20,required=('screen','holdout')):
    m=d['samples']
    need(len(m)>=15 and d['final_check'] is d['after_release'] is d['seen'] is True,'monitor coverage')
    need(type(d['end_ns']) is int,'monitor end')
    need(m[0]['delta_mJ']==0 and m[0]['start_ns']>0 and m[-1]['sample_ns']<d['end_ns']<120*10**9,'monitor span')
    need(m[12]['sample_ns']<rows[0]['include_start'] and rows[-1]['checked_ns']<m[-2]['start_ns'],'bracket')
    need(m[11]['start_ns']>=11_900_000_000 and all(
        m[k+1]['start_ns']-m[k]['sample_ns']>=990_000_000 for k in range(11)),'idle span')
    for i,x in enumerate(m):
        need(set(x)==set('W limit enforced C util clock flags start_ns e0_ns e1_ns sample_ns delta_mJ external compute new_mixed retry_bad'.split()),'sensor columns')
        need(all(type(v) in (float,int) and math.isfinite(v) and v>=0 for v in x.values()),'sensor range')
        exact_fields(x,'C util clock flags start_ns e0_ns e1_ns sample_ns delta_mJ new_mixed retry_bad'.split())
        verify_sample(x)
        need(x['start_ns']<=x['e0_ns']<=x['e1_ns']<=x['sample_ns'] and
             0<=x['util']<=100 and 0<=x['W']<2000 and x['C']>=0 and 0<=x['compute']<=x['external'],'fields')
        if i<12:need(x['C']<60 and x['W']<170 and x['util']<25,'idle')
        if i>=4:need(min(t['external'] for t in m[i-4:i+1])<15,'persistent')
        if i:
            y=m[i-1]
            need(x['start_ns']>y['sample_ns'] and x['delta_mJ']>=y['delta_mJ'],'monitor sequence')
    power=retries(m,d['rechecks'])
    start=rows[first]['include_start'];stop=rows[-1]['checked_ns']
    i=max(i for i,x in enumerate(m) if x['sample_ns']<=start)
    j=min(j for j,x in enumerate(m) if x['start_ns']>=stop)
    a,b=m[i],m[j]
    w=(b['delta_mJ']-a['delta_mJ'])*2_000_000/(b['e1_ns']+b['e0_ns']-a['e1_ns']-a['e0_ns'])
    readings=checkpoints(d,rows,required)
    return dict(samples=len(m),checkpoints=len(d['checkpoints']),active=readings,max_gap_ns=max(y['start_ns']-x['start_ns'] for x,y in zip(m,m[1:])),
                power_readings=len(power),above_threshold=sum(r['W']>400 for r in power),peak_software=max(r['W'] for r in power),
                peak_temp=max(r['C'] for r in power),max_compute=max(r['compute'] for r in m),
                max_external=max(r['external'] for r in m),max_new_mixed=max(r['new_mixed'] for r in m),rechecks=len(d['rechecks']),
                bracket=[i,j],bracket_W=w,power_certified=False)
def validate(plan,doc):
    need(set(doc)==set('complete input_contract rows code device_capacity samples checkpoints rechecks seen final_check after_release winner end_ns summary'.split()),'record columns')
    need(doc['complete'] is True and 'exception_type' not in doc and doc['input_contract']==p.RECEIPT,'status')
    need(doc['code']=={k:sha((root/k).read_bytes()) for k in ['protocol.py','preflight.py','observer.py','device.py']},'executables')
    arms=plan['arms'];rows=doc['rows'];caps=doc['device_capacity']
    need(len(rows)==len(plan['schedule']) and set(caps)==set(arms),'length')
    for k,b in caps.items():need(type(b) is int and 0<b*arms[k]['nt']<=1536,'resident capacity')
    last=0;pick=None;times={}
    for i,(r,entry) in enumerate(zip(rows,plan['schedule'])):
        mode,n,side,tag,count=entry
        need(set(r)==set('phase index side tag count words errors boundaries include_start begin_ns end_ns checked_ns event_ns wall_ns'.split()),'batch columns')
        need(all(type(v) is int for k,v in r.items() if k not in ('tag','phase','boundaries')),'batch types')
        if mode=='holdout' and pick is None:
            pick=p.choose(rows[:i],arms)
            need(pick==doc['winner'],'selection drift')
        if tag=='pick':tag=pick
        need([r[x] for x in ('phase','index','side','tag','count')]==[mode,n,side,tag,count],'batch')
        need(r['words']==p.WORDS*count and r['errors']==0 and r['boundaries'] is True,'comparison')
        need(last<=r['include_start']<=r['begin_ns']<r['end_ns']<r['checked_ns'],'ordering')
        need(0<r['event_ns']<1_200_000_000 and r['wall_ns']==r['end_ns']-r['begin_ns']<1_400_000_000,'timing')
        last=r['checked_ns']
        if mode in ('screen','holdout'):
            v=times.setdefault(mode,[0,0,0])
            v[0]+=count;v[1]+=r['wall_ns'];v[2]+=last-r['include_start']
    z=p.result(rows,pick)
    need(doc['summary']==z and z['words']==1420492800 and z['launches']==340,'totals')
    timing={k:dict(launches=n,timed_ns=t,batch_ns=b,
        clock_TOPS=n*p.OPS/(1000*t),including_checks_TOPS=n*p.OPS/(1000*b)) for k,(n,t,b) in times.items()}
    return dict(result=z,timing=timing,coverage=meter(doc,rows),positions=positions(rows,pick),
            resident={k:v*arms[k]['nt']//32 for k,v in caps.items()})
if __name__=='__main__':
    plan=frozen()
    if len(sys.argv)==2:
        data=json.loads(gzip.decompress(Path(sys.argv[1]).read_bytes()))
        print(json.dumps(validate(plan,data),allow_nan=False,separators=(',',':')))
    else:
        print('Plan only. No device result being reviewed.')
