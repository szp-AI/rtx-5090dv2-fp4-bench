"""Replay the wait strategy study without importing numerical DLLs or using a GPU."""
from pathlib import Path
import statistics,sys,base64,json,gzip,re,hashlib,itertools
root=Path(__file__).resolve().parent
old=root.parent/'r40' if (root.parent/'r40').is_dir() else root
sys.path.insert(0,str(old))
from audit_host import verify,content,check,sha,PERIOD,L,plan_context,distribution
VAR=1250000
ORDER=[[0,VAR,VAR,0],[VAR,0,0,VAR]]
def digest(p):return sha(p.read_bytes()).hex()
def unpack(raw):return base64.b64decode(raw,validate=True)
def read(name):
    p=root/name
    buf=p.read_bytes()
    return json.loads(gzip.decompress(buf) if p.suffix=='.gz' else buf)
def replay(group,offset=0):
    check(len(group)==2,'paired block')
    result=[]
    for side,item in enumerate(group):
        expected=unpack(item['expected'])
        check(len(item['runs'])==4,'order length')
        rows=[]
        for j,record in enumerate(item['runs']):
            m=record['meta']
            check(m['source']==digest(old/'pipeline.py'),'frozen pipeline')
            check(m['flag']=='paced-pilot' and m['samples']==64 and m['chunk']==0
                  and m['pace_ns']==PERIOD and m['model_delay_ns']==12000000,'trial')
            data={k:unpack(v) for k,v in record['fields'].items()}
            z=verify(m,data,expected)
            check(record['slack_ns']==ORDER[side][j] and 0<record['process_ns']<=16*z['elapsed_ns'],'condition')
            rows.append(dict(name=f's{side+offset}r{j}',slack_ns=record['slack_ns'],
                process_ns=record['process_ns'],data={k:v for k,v in z.items() if k!='checked_blocks'}))
        check(len({x['data']['context'] for x in rows})==1,'input pairing')
        result.extend(rows)
    check(result[0]['data']['lock']!=result[4]['data']['lock'],'repeated plan')
    return result
def both(rows):
    out={}
    for key in [0,VAR]:
        a=[r for r in rows if r['slack_ns']==key]
        times=[r['data'] for r in a]
        denominator=sum(x['elapsed_ns'] for x in times)
        out[str(key)]=dict(shots=sum(x['shots'] for x in times),late=sum(x['after_due'] for x in times),
            over=sum(x['service_over_period'] for x in times),cpu_fraction=sum(x['process_ns'] for x in a)/denominator,
            elapsed_ns=denominator)
    return out
def result(rows):
    z=both(rows);a,b=z.values()
    return dict(results=z,holdout=VAR if b['late']<a['late'] and b['over']<=a['over'] else None)
def check_plan(cfg,entries,study):
    check(study['scope']=='synthetic host only' and study['device_pass'] is None and
          study['pcie_pass'] is None and study['shape']==[16,4,64] and study['order']==ORDER*8
          and study['pace_ns']==PERIOD and study['release_ns']==12000000 and study['full']==L,'plan')
    need=['pipeline.py','pacer.py','pacing_study.py','jitter.c','jitter.dll',
           'host.c','host.dll','engine.py','audit_host.py','frames.py','preseal.py']
    check(set(study['source'])==set(need),'source coverage')
    for k in need:
        h=study['source'][k]
        check(re.fullmatch(r'[a-f0-9]{64}',h),'fingerprint')
        if not k.endswith('.dll'):check(h==digest((root if (root/k).is_file() else old)/k),'source '+k)
    check(cfg['plan']==digest(root/'study.json'),'plan fingerprint')
    check(len(entries)==64 and cfg['entries']==entries and cfg['decision']==result(entries),'decision')
    check(len({r['data']['lock'] for r in entries})==16,'fresh inputs')
    paired=[]
    for i in range(0,len(entries),4):
        a,b=both(entries[i:i+4]).values()
        paired.append(a['late']-b['late'])
    return dict(summary=result(entries),reductions=paired,wins=sum(i>0 for i in paired),
                equal=paired.count(0),losses=sum(i<0 for i in paired))
def load_trials():
    short=replay(read('preliminary.json.gz'))
    rows=sum([replay(read('paired'+str(i)+'.json.gz'),2*i) for i in range(8)],[])
    out=check_plan(read('pilot.json.gz'),rows,read('study.json'))
    check(len({x['data']['lock'] for x in short+rows})==18,'overlap')
    return dict(preliminary=both(short),paired=out)
def manifest():
    files=set()
    for s in (root/'SHA256SUMS').read_text('ascii').splitlines():
        h,path=s.split('  ')
        check(path not in files and re.fullmatch('[-A-Za-z0-9._]+',path) and
              digest(root/path)==h,'manifest '+path)
        files.add(path)
    required={'paired'+str(i)+'.json.gz' for i in range(8)}
    required.update(['pacing_study.py','pacer.py','jitter.c','audit_wait.py','test_wait.py',
        'preliminary.json.gz','pilot.json.gz','study.json','full.json.gz','plan.json','lock.json',
        'condition.json','run.json'])
    check(required<=files,'missing release files')
def final(r,study,p,lock,condition,run):
    check(condition['pilot']==sha(gzip.decompress((root/'pilot.json.gz').read_bytes())).hex()
          and condition['arm_ns']==run['slack_ns']==VAR and condition['source']==study['source']
          and run['name']=='complete' and type(run['process_ns']) is int and
          0<run['process_ns']<=16*r['elapsed_ns'],'locked implementation')
    check(run['data']=={k:v for k,v in r.items() if k!='checked_blocks'},'run summary')
    check(r['scope']=='synthetic CPU only' and r['mode']=='heldout' and r['device_pass'] is None
          and r['pcie_pass'] is None and p['external_reviewer'] is False and p['device_pass'] is None,'scope')
    check(condition['plan']==lock['plan']==digest(root/'plan.json') and
          plan_context(p).hex()==lock['context']==r['context'],'plan')
    for k,f in [('native_source','host.c'),('host_source','engine.py'),('framing_source','frames.py'),
                ('preseal_source','preseal.py'),('native_binary','host.dll')]:
        check(p[k]==study['source'][f],'source '+f)
    check(p['shots']==L and r['shots']==L==lock['unique_inputs']==lock['unique_outputs'] and
          lock['precommitted_local_only'] is True and lock['size']==5853440 and
          lock['manifest']==r['lock'] and lock['manifest']!=json.loads((old/'lock.json').read_bytes())['manifest'],
          'distinct locked inputs')
    check([r[k] for k in ('words','batches','pace_ns','model_delay_ns','input_bytes','hashed_raw_output_bytes','chunk')]==
          [359635353600,5380,PERIOD,12000000,1080486489600,5754165657600,0],'work')
    blocks=r['checked_blocks']
    check(len(blocks)==L//64,'block count')
    prev=-1;last=0;over=late=wide=0
    for i,(j,a,b,s,hi,q,lag) in enumerate(blocks):
        check(j==64*i and prev<a<b and j*PERIOD<=a and b>(j+63)*PERIOD and last<b,'schedule')
        check(0<=s<=q<=64 and (s>0)==(hi>PERIOD) and (q>0)==(lag>0)
              and 0<hi<=b-a and b-(j+64)*PERIOD<=lag,'miss count')
        over+=s;late+=q;wide+=int(b-a>64*PERIOD)
        prev=a;last=b
    check((over,late,wide)==(r['service_over_period'],r['after_due'],r['over_64_span']),'block total')
    check(last==r['last_commit_ns'] and 0<=r['elapsed_ns']-last<100000000 and
          r['budget_margin_ns']==PERIOD*L-r['elapsed_ns'],'wall')
    check(max(x[4] for x in blocks)==r['stats_ns']['service']['max'] and
          max(x[6] for x in blocks)==r['stats_ns']['due_lag']['max'],'maxima')
    for a in r['stats_ns'].values():
        check(a['min']<=a['median']<=a['p95']<=a['p99']<=a['max'] and a['min']<=a['mean']<=a['max'],'quantiles')
    return dict(shots=L,words=r['words'],over=over,late=late,wide=wide,elapsed_ns=r['elapsed_ns'],
          margin_ns=r['budget_margin_ns'],cpu_fraction=run['process_ns']/r['elapsed_ns'])
def main(path=None):
    manifest()
    summary=load_trials()
    check(summary['paired']['summary']['holdout']==VAR,'selection')
    names=['full.json.gz','study.json','plan.json','lock.json','condition.json','run.json']
    full,study,p,key,cfg,run=map(read,names)
    check(key['manifest'] not in {x['data']['lock'] for x in read('pilot.json.gz')['entries']},'reuse')
    summary['full']=final(full,study,p,key,cfg,run)
    if path:
        expected=(path/'expected.bin').read_bytes()
        m,parts=content(path/'complete.npz')
        check(m['source']==study['source']['pipeline.py'] and m['plan']==p and
              full==verify(m,parts,expected),'full local records')
        summary['local_receipts']=L
    return summary
if __name__=='__main__':
    print(json.dumps(main(Path(sys.argv[1]) if len(sys.argv)>1 else None),indent=2,allow_nan=False))
