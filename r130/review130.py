"""Original admission plus the additional physical proof, same-board and paired-count checks."""
from pathlib import Path
import json,gzip,base64,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents130 import need,sha,enc,ROOT,HERE,schedule as p,paired,proof_check,study
import plan130
ORDER={'basis':(),'partial':('basis',),'trial':('basis','partial')}
SOURCES=('parents130.py','plan130.py','core130.py','review130.py','session130.py')
def programs():return {k:sha((HERE/k).read_bytes()) for k in SOURCES}
def unpack(blob):
    raw=gzip.decompress(blob)
    d=json.loads(raw)
    need(enc(d)==raw,'canonical encoding')
    return d
def stats(k,doc):
    size,rows={'basis':(90,717),'partial':(8,24),'trial':(18,2232)}[k]
    need(len(doc['rows'])==rows,'row count')
    return dict(loaded=size,returned=size,inputs_after=size,seeded=rows,kept=0,starts=0,c_after=0,results=rows)
def check_rows(q,d):
    p.capacity(q,d['device_capacity'])
    need(d['input_readback']==[h for a in q['inputs'] for h in a],'source readback')
    keys=set('phase index side tag count include_start begin_ns end_ns checked_ns event_ns wall_ns words errors boundaries grid nt rounds result'.split())
    last=0
    need(len(d['rows'])==len(q['order'])==24,'proof count')
    for row,x in zip(d['rows'],q['order'],strict=True):
        need(set(row)==keys and row['boundaries'] is True,'result fields')
        need(all(type(v) is int and 0<=v<2**53 for k,v in row.items() if k not in ('phase','tag','result','boundaries')),'integers')
        need([row[k] for k in ('phase','index','side','tag','grid','nt','rounds','result')]==x,'inputs, arms and outputs')
        need(row['count']==1 and row['words']==p.WORDS and row['errors']==0,'exact output')
        a,b,c,z=[row[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need(last<a<b<c<z and a<100*10**9 and 0<c-b==row['wall_ns']<1400*10**6 and
             0<row['event_ns']<1200*10**6,'timing')
        last=z
def supplement(d):
    sys.path.insert(0,str(ROOT/'r61'))
    import review,paired78,clients
    need(set(d)==set('plan code complete device_capacity rows input_readback samples checkpoints end_ns rechecks seen final_check after_release paired_queries client_checks'.split()),'supplement')
    q=plan130.extra(p.proof())
    need(d['plan']==sha(enc(q)) and d['code']==p.source() and d['complete'] is True,'proof')
    check_rows(q,d)
    coverage=review.meter(d,d['rows'],first=0,required=('partial',))
    times=d['samples'][12:-1]
    gap=max(b['e1_ns']-a['e0_ns'] for a,b in zip(times,times[1:]))
    need(gap<=10**9 and all(v['W']>0 for v in d['samples']) and
         all(v['W']>0 for r in d['rechecks'] for v in r[3:]),'power coverage')
    return dict(results=24,words=p.WORDS*24,monitor=coverage,dual=paired78.verify(d),
        pairs=clients.sequence(d),internal_gap=gap,throughput=None)
def dependencies(k,prior):
    need(k in ORDER and all(v in prior and len(prior[v])==2 for v in ORDER[k]),'prerequisites')
    return {j:[sha(z) for z in prior[j]] for j in ORDER[k]}
def make(k,blob,actual,epoch,prior):
    return dict(stage=k,acquisition=programs(),previous=dependencies(k,prior),payload=sha(blob),transfers=actual,board=epoch)
def review(k,pair,prior):
    blob,meta=pair
    doc=unpack(blob);info=unpack(meta)
    need(enc(info)==enc(make(k,blob,stats(k,doc),info['board'],prior)),'acquisition evidence')
    checks=paired.audit(info['board'],doc)
    if k!='basis':
        need(enc(unpack(prior['basis'][0])['device_capacity'])==enc(doc['device_capacity']),'capacity drift')
    if k=='basis':result=proof_check.audit(blob)
    elif k=='partial':result=supplement(doc)
    else:
        need(base64.b64decode(doc['validation'],validate=True)==prior['basis'][0],'embedded basis')
        result=study.audit(blob)
    return dict(policy=result,board=checks,transfers=info['transfers'])
def paths(base,k):
    need(k in ORDER,'stage name')
    return [base/(k+z) for z in ('.json.gz','.evidence.json.gz','.private')]
def link(scope,base,k,pair):paired.epoch.link(scope,paths(base,k)[2],'R130/'+k,pair)
def same(scope,base,k,pair):paired.epoch.verify(scope,paths(base,k)[2],'R130/'+k,pair)
def audit(base,scope=None,proofs=False):
    previous={}
    reports={}
    for k in ORDER:
        if k=='trial' and proofs:break
        a,b,_=paths(base,k)
        need(not a.is_symlink() and not b.is_symlink(),'record path')
        pair=[a.read_bytes(),b.read_bytes()]
        if scope is not None:same(scope,base,k,pair)
        reports[k]=review(k,pair,previous)
        previous[k]=pair
    return previous,reports
def summary(k,z):
    m=z['policy']
    d=dict(stage=k,actual=z['transfers'],polls=z['board']['polls'])
    if k=='trial':d.update(candidates=m['results']['candidates'],usable=m['timing_usable'],ranges=m['exact_tensor_ranges'])
    return d
if __name__=='__main__':
    emit=sys.argv[1:2]==['--records']
    need(len(sys.argv)==2+int(emit),'one local record folder')
    previous,reports=audit(Path(sys.argv[-1]))
    print(enc(reports if emit else [summary(k,z) for k,z in reports.items()]).decode())
