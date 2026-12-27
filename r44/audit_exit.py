"""Replay CPU-only validation, closure policy selection, and distinct clock boundaries."""
from pathlib import Path
import sys,base64,gzip,json,re,collections,statistics,struct
here=Path(__file__).resolve().parent
orig=here.parent/'r40'
prior=here.parent/'r43'
sys.path.insert(0,str(orig))
from audit_host import content,verify,check,L,PERIOD,sha,plan_context,distribution
def digest(f):return sha(f.read_bytes()).hex()
def read(f):
    raw=(here/f).read_bytes()
    return json.loads(gzip.decompress(raw) if f.endswith('.gz') else raw)
def rawsha(f):return sha(gzip.decompress((here/f).read_bytes())).hex()
def validhash(x):return isinstance(x,str) and bool(re.fullmatch('[0-9a-f]{64}',x))
def b64(x):return base64.b64decode(x,validate=True)
ORDER=[['lifo','fanout','fanout','lifo'],['fanout','lifo','lifo','fanout']]*8
def verify_manifest():
    expected=set('trial44.py closing_study.py audit_exit.py test_exit.py scheme.json pilot.json.gz plan.json lock.json condition.json run.json full.json.gz README.md LICENSE .gitattributes'.split())
    expected.update(f'paired{i}.json.gz' for i in range(8))
    seen=set()
    for line in (here/'SHA256SUMS').read_text('ascii').splitlines():
        h,path=line.split('  ')
        check(path not in seen and path in expected and digest(here/path)==h,'unexpected file or hash '+path)
        seen.add(path)
    check(seen==expected,'release incomplete')
def study(s):
    check(s['scope']=='CPU only, measured until all six worker exits verified' and
          s['device_pass'] is None and s['pcie_pass'] is None and s['write_files_included'] is False,
          'scope')
    check(s['short']==64 and s['long']==86080 and s['order']==ORDER and s['step_ns']==PERIOD
          and s['delay_ns']==12000000 and s['final_wait_ns']==1250000,'schedule')
    check(s['choice']=='fanout only if strictly faster in more than eight groups and in total over all trials'
      and s['score']=='checked_ns minus drained_ns' and s['end']=='checked_ns','score')
    sources={'trial44.py':here,'closing_study.py':here,'pacer.py':prior,'jitter.c':prior}
    sources.update({x:orig for x in ('engine.py','host.c','pipeline.py','audit_host.py','frames.py','preseal.py')})
    check(set(s['source'])==set(sources)|{'host.dll','jitter.dll'},'source set')
    for k,parent in sources.items():check(s['source'][k]==digest(parent/k),'changed '+k)
    old=json.loads((prior/'study.json').read_bytes())['source']
    for key in ('host.dll','jitter.dll'):
        check(validhash(s['source'][key]) and s['source'][key]==old[key],'binary identity')
def clock(x,final,elapsed,expected):
    check(set(x)==set('policy workers alive drained_ns requested_ns closed_ns checked_ns elapsed_definition'.split()),
          'endpoint layout')
    check(expected in ('lifo','fanout') and expected==x['policy'],'policy')
    check(x['elapsed_definition']=='all six worker exits checked before serialization','stop time')
    check(type(x['workers']) is int and type(x['alive']) is int and x['workers']==6 and x['alive']==0,'liveness')
    d,r,c,z=[x[k] for k in ('drained_ns','requested_ns','closed_ns','checked_ns')]
    check(all(type(t) is int for t in (d,r,c,z,final,elapsed)) and
          0<final<=d<=r<=c<=z==elapsed and d<c and z-final<100000000,'clock order')
    check(expected=='lifo' or d<r,'missing dispatch')
    return dict(legacy_ns=d,signal_ns=r-d,wait_ns=c-r,check_ns=z-c,shutdown_ns=c-d,total_extra_ns=z-d)
def note(row,summary,mode,label):
    check(row['file']==label and row['source']==digest(here/'trial44.py'),'job')
    check(row['context']==summary['context'] and row['lock']==summary['lock'] and
          row['last_ns']==summary['last_commit_ns'] and row['elapsed_ns']==summary['elapsed_ns'] and
          row['late']==summary['after_due'] and row['over']==summary['service_over_period'],'summary')
    check(type(row['process_ns']) is int and 0<row['process_ns']<=16*row['elapsed_ns'],'process time')
    check(set(row['evidence'])=={'columns','receipts','finals'} and all(validhash(z) for z in row['evidence'].values()),'evidence')
    return clock(row['endpoints'],row['last_ns'],row['elapsed_ns'],mode)
def compare(m,row):
    check(m['source']==row['source'] and m['endpoints']==row['endpoints'] and
          all(m[k]==row['evidence'][k] for k in ('columns','receipts','finals')),'raw evidence')
def parameters(p,src):
    check(p['external_reviewer'] is False and p['device_pass'] is None and p['shots']==L
          and p['group']==16 and p['period_ns']==PERIOD and p['model_delay_ns']==12000000 and
          p['words']==4177920 and p['input_bytes']==12552120 and p['scope']=='synthetic-host-replay/1'
          and p['mode']=='raw complete shot readers','plan')
    for k,f in [('native_source','host.c'),('host_source','engine.py'),('framing_source','frames.py'),
                ('preseal_source','preseal.py'),('native_binary','host.dll')]:
        check(p[k]==src[f],'plan source '+f)
def replay_group(group,items,i,src):
    raw=b64(group['expected'])
    check(len(group['runs'])==len(items)==4 and len(raw)==4352,'group size')
    scores=collections.defaultdict(list)
    for j,(run,row) in enumerate(zip(group['runs'],items)):
        m=run['meta']
        parameters(m['plan'],src)
        check(m['flag']=='paced-pilot' and m['samples']==64 and m['pace_ns']==PERIOD
          and m['model_delay_ns']==12000000 and m['chunk']==0,'pilot type')
        fields={k:b64(v) for k,v in run['fields'].items()}
        check({k:len(v) for k,v in fields.items()}==dict(samples=9216,receipts=6144,finals=512),'trial bytes')
        z=verify(m,fields,raw)
        tag=ORDER[i][j]
        t=note(row,z,tag,f'p{i}r{j}')
        compare(m,row)
        scores[tag].append(t['total_extra_ns'])
    check(len({x['context'] for x in items})==len({x['lock'] for x in items})==1,'pairing')
    return scores
def trials(pilot,src):
    rows=pilot['entries']
    check(len(rows)==64 and pilot['scheme']==digest(here/'scheme.json'),'pilot scheme')
    costs={'lifo':[],'fanout':[]}
    diff=[]
    for i in range(8):
        groups=read(f'paired{i}.json.gz')
        check(len(groups)==2,'two groups')
        for j,g in enumerate(groups):
            k=i*2+j
            z=replay_group(g,rows[4*k:4*k+4],k,src)
            diff.append(sum(z['lifo'])-sum(z['fanout']))
            for name in costs:costs[name].extend(z[name])
    check(len({x['lock'] for x in rows})==16==len({x['context'] for x in rows}),'pilot overlap')
    wins=sum(x>0 for x in diff)
    policy='fanout' if wins>8 and sum(diff)>0 else 'lifo'
    check(pilot['decision']==dict(gain_ns=diff,wins=wins,policy=policy),'selection')
    return dict(selected=policy,wins=wins,reductions_ns=diff,
                stats_ns={k:distribution(v) for k,v in costs.items()})
def full(d,s,p,k,c,r,pilot,policy):
    parameters(p,s['source'])
    check(d['scope']=='synthetic CPU only' and d['device_pass'] is None and d['pcie_pass'] is None and
          d['mode']=='heldout','wrong scope')
    check(c==dict(scheme=digest(here/'scheme.json'),pilot=rawsha('pilot.json.gz'),lock=digest(here/'lock.json'),
                   policy=policy),'precommit')
    check(k['precommitted_local_only'] is True and k['manifest']==d['lock'] and k['plan']==digest(here/'plan.json')
        and k['context']==plan_context(p).hex()==d['context'] and k['size']==5853440 and k['elapsed_ns']>0
        and k['unique_inputs']==k['unique_outputs']==L,'lock')
    for package in [orig,prior]:
        prev=json.loads((package/'lock.json').read_bytes())
        check(prev['manifest']!=d['lock'] and prev['context']!=d['context'],'previous run reused')
    check(not any(x['context']==d['context'] or x['lock']==d['lock'] for x in pilot['entries']),'pilot reused')
    check([d[u] for u in ('shots','batches','words','input_bytes','hashed_raw_output_bytes','chunk','pace_ns','model_delay_ns')]
        ==[86080,5380,359635353600,1080486489600,5754165657600,0,20889600,12000000],'volume')
    check(len(d['checked_blocks'])==1345,'coverage')
    a0=b0=-1
    over=late=wide=0
    for i,(j,a,b,slow,maximum,later,lag) in enumerate(d['checked_blocks']):
        check(all(type(t) is int for t in (j,a,b,slow,maximum,later,lag)) and
           j==64*i and a0<a<b and b0<b and j*PERIOD<=a and (j+63)*PERIOD<b,'order')
        check(0<=slow<=later<=64 and 0<maximum<=b-a and (slow>0)==(maximum>PERIOD) and
            (lag>0)==(later>0) and b-(j+64)*PERIOD<=lag<=b-(j+1)*PERIOD,'block')
        over+=slow;late+=later;wide+=int(b-a>64*PERIOD)
        a0=a;b0=b
    check((over,late,wide)==(d['service_over_period'],d['after_due'],d['over_64_span'])
      and d['last_commit_ns']==b0 and d['budget_margin_ns']==L*PERIOD-d['elapsed_ns'],'counts')
    for v in d['stats_ns'].values():
        check(v['min']<=v['median']<=v['p95']<=v['p99']<=v['max'] and v['min']<=v['mean']<=v['max'],'distribution')
    check(max(x[4] for x in d['checked_blocks'])==d['stats_ns']['service']['max'] and
          max(x[-1] for x in d['checked_blocks'])==d['stats_ns']['due_lag']['max'],'maxima')
    t=note(r,d,policy,'complete')
    check(d['elapsed_ns']-d['final_tail_ns']>=PERIOD*(L-1) and d['final_tail_ns']>=12000000+t['total_extra_ns'],'last start')
    return dict(shots=L,over=over,late=late,elapsed_ns=d['elapsed_ns'],pre_shutdown_margin_ns=L*PERIOD-t['legacy_ns'],
                checked_margin_ns=d['budget_margin_ns'],workers_alive=r['endpoints']['alive'],**t)
def main(folder=None):
    verify_manifest()
    s=read('scheme.json')
    study(s)
    p=read('pilot.json.gz')
    pilot=trials(p,s['source'])
    data,key,params,cfg,record=[read(k) for k in ['full.json.gz','lock.json','plan.json','condition.json','run.json']]
    result=dict(pilot=pilot,holdout=full(data,s,params,key,cfg,record,p,pilot['selected']))
    if folder:
        m,parts=content(folder/'complete.npz')
        compare(m,record)
        check(m['plan']==params and verify(m,parts,(folder/'expected.bin').read_bytes())==data,'full raw data')
        result['verified_receipts']=L
    return result
if __name__=='__main__':
    print(json.dumps(main(Path(sys.argv[1]) if len(sys.argv)>1 else None),indent=2,allow_nan=False))
