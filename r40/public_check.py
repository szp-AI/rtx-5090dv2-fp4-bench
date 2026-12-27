"""CPU replay and summary checks. Only the Python standard library is required."""
from pathlib import Path
import sys,gzip,json,base64,re,hashlib
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from audit_host import *
def load(name):
    f=root/name
    s=f.read_bytes()
    return json.loads(gzip.decompress(s) if name.endswith('.gz') else s)
def file_hash(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def manifest():
    names=set()
    for row in (root/'SHA256SUMS').read_text('ascii').splitlines():
        h,name=row.split('  ')
        check(name not in names and re.fullmatch('[-a-zA-Z._0-9]+',name),'manifest')
        check(file_hash(root/name)==h,'modified '+name)
        names.add(name)
    check({'host.c','engine.py','pipeline.py','frames.py','audit_host.py','preseal.py','validate.py',
        'pilot.json.gz','full.json.gz','vectors.json','public_check.py','plan.json','lock.json','test_host.py'}
        <=names,'manifest coverage')
def pilots():
    bundle=load('pilot.json.gz')
    expects=[base64.b64decode(b,validate=True) for b in bundle['expected']]
    check(len(expects)==2 and expects[0]!=expects[1],'locks')
    stats={}
    for side in range(2):
        for j,key in enumerate([f'pilot{side}0',f'pilot{side}1',f'paced{side}']):
            run=bundle['runs'][key]
            m=run['meta']
            check(m['source']==file_hash(root/'pipeline.py'),'pilot version')
            parts={k:base64.b64decode(v,validate=True) for k,v in run['buffers'].items()}
            d=verify(m,parts,expects[side])
            check(d['shots']==64 and d['chunk']==(65536 if j<2 and (j^side) else 0) and
                  d['pace_ns']==(PERIOD if j==2 else 0),'pilot order')
            stats[key]={k:d[k] for k in ['elapsed_ns','budget_margin_ns','chunk','pace_ns','service_over_period','after_due']}
    return stats
def summary(d):
    p=load('plan.json')
    lock=load('lock.json')
    for k,name in [('native_source','host.c'),('host_source','engine.py'),('framing_source','frames.py'),
                   ('preseal_source','preseal.py')]:
        check(p[k]==file_hash(root/name),'plan source')
    check(lock['plan']==file_hash(root/'plan.json') and lock['context']==plan_context(p).hex()==d['context'],'context')
    check(lock['size']==(L+L//N)*64 and lock['manifest']==d['lock'] and
          lock['unique_inputs']==lock['unique_outputs']==L and lock['precommitted_local_only'],'lock summary')
    check(d['mode']=='heldout' and d['device_pass'] is None and d['pcie_pass'] is None and
          d['scope']=='synthetic CPU only' and d['chunk']==0,'stress scope')
    check((d['shots'],d['batches'],d['input_bytes'],d['hashed_raw_output_bytes'],d['words'])==
        (L,L//N,L*I,L*4*B,L*B//4),'byte totals')
    check(d['pace_ns']==PERIOD and d['model_delay_ns']==12000000,'cadence')
    z=d['checked_blocks'];prev=0;miss=late=span=0
    check(len(z)==L//64,'64-shot windows')
    for i,(j,a,b,s,high,due,lag) in enumerate(z):
        check(j==64*i and a>=j*PERIOD and a<b and a>prev and b>(j+63)*PERIOD,'block order')
        check(0<=s<=64 and 0<=due<=64 and (s>0)==(high>PERIOD) and (lag>0)==(due>0),'tails')
        check(s<=due and b-PERIOD*(j+64)<=lag and high<=b-a,'block range')
        span+=int(b-a>PERIOD*64)
        miss+=s;late+=due;prev=a
    check(miss==d['service_over_period'] and late==d['after_due'] and span==d['over_64_span'],'delays')
    check(d['last_commit_ns']==z[-1][2] and d['elapsed_ns']>=d['last_commit_ns'] and
          d['budget_margin_ns']==L*PERIOD-d['elapsed_ns'],'duration')
    for v in d['stats_ns'].values():
        check(v['min']<=v['median']<=v['p95']<=v['p99']<=v['max'] and v['min']<=v['mean']<=v['max'],'quantiles')
    check(d['stats_ns']['service']['max']==max(r[4] for r in z) and
          d['stats_ns']['due_lag']['max']==max(r[6] for r in z),'extremes')
    return {k:v for k,v in d.items() if k not in ['checked_blocks','stats_ns']}
def vectors():
    x=load('vectors.json')
    check(len(x['structured'])==len(x['unstructured'])==4,'oracle coverage')
    rows=x['structured']+x['unstructured']
    check(all(len({r[k] for r in rows})==8 for k in ['wire','output']),'independent inputs')
    check(all(r['words']==B//4 for r in rows) and sum(r['zeros'] for r in x['unstructured'])==527520,'oracle')
    return sum(r['words'] for r in rows)
def local(path):
    check(file_hash(path/'expected.bin')==load('lock.json')['manifest'],'local manifest')
    m,parts=content(path/'complete.npz')
    check(m['plan']==load('plan.json') and m['source']==file_hash(root/'pipeline.py'),'runner')
    raw=verify(m,parts,(path/'expected.bin').read_bytes())
    check(raw==load('full.json.gz'),'summary reproduction')
if __name__=='__main__':
    manifest()
    print('CPU fixtures, words',vectors())
    print(json.dumps(pilots(),indent=2))
    print(json.dumps(summary(load('full.json.gz')),indent=2))
    if len(sys.argv)==2:
        local(Path(sys.argv[1]))
        print('All local receipts replayed')
