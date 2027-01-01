"""Re-evaluate the original proof and scoring policies and check the additional evidence."""
from pathlib import Path
import gzip,json,sys,base64
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inputs118 import p,enc,digest,need,aux,guard,verify105,screens,ROOT,HERE,WORDS
SOURCES=('inputs118.py','receiver118.py','core118.py','review118.py','session118.py')
ORDER={105:(),116:(105,),106:(105,116),113:(105,116)}
def programs():
    return {k:digest((HERE/k).read_bytes()) for k in SOURCES}
def unpack(blob):
    plain=gzip.decompress(blob)
    d=json.loads(plain)
    need(enc(d)==plain,'canonical encoding')
    return d
def expected(k,doc):
    size,rows,seeds,keep={105:(88,1543,672,193),116:(56,535,112,193),
        106:(18,1854,0,0),113:(18,1080,0,0)}[k]
    need(len(doc['rows'])==rows,'completed count')
    return dict(loaded=size,returned=size,inputs_after=size,seeded=rows-keep,kept=keep,
        starts=seeds,c_after=seeds,results=rows)
def supplement(doc):
    import clients,paired78
    sys.path.insert(0,str(ROOT/'r61'))
    import review
    keys='plan code complete device_capacity rows input_readback samples checkpoints end_ns rechecks seen final_check after_release paired_queries client_checks'.split()
    need(set(keys)==set(doc) and doc['complete'] is True,'supplement fields')
    q=p.schema();e=aux.frozen()
    need(doc['plan']==digest(enc(e)) and doc['code']==p.code(),'supplement plan')
    p.capacity(q,doc['device_capacity'])
    need(doc['input_readback']==[v for row in e['inputs'] for v in row],'source integrity')
    rows=doc['rows']
    t=0
    for r,plan in zip(rows,e['rows'],strict=True):
        t=verify105.check_row(q,r,plan,t)
    need(len(rows)==535 and sum(r['launches'] for r in rows)==535,'launches')
    coverage=review.meter(doc,rows,first=0,required=('control','signed','mixed'))
    times=doc['samples'][12:-1]
    gap=max(b['e1_ns']-a['e0_ns'] for a,b in zip(times,times[1:]))
    need(gap<=10**9 and all(v['W']>0 for v in doc['samples']) and
        all(v['W']>0 for r in doc['rechecks'] for v in r[3:]),'power coverage')
    return dict(results=len(rows),output_words=WORDS*len(rows),monitor=coverage,
        dual=paired78.verify(doc),pairs=clients.sequence(doc),internal_gap=gap,throughput=None)
def dependencies(k,previous):
    need(type(k) is int and k in ORDER and all(j in previous for j in ORDER[k]),'missing prerequisite')
    return {str(j):[digest(z) for z in previous[j]] for j in ORDER[k]}
def make(k,blob,stats,epoch,previous):
    return dict(stage=k,acquisition=programs(),previous=dependencies(k,previous),payload=digest(blob),
        transfers=stats,board=epoch)
def review(k,pair,previous):
    blob,meta=pair
    doc=unpack(blob);info=unpack(meta)
    need(enc(info)==enc(make(k,blob,expected(k,doc),info['board'],previous)),'acquisition evidence')
    checks=guard.audit(info['board'],doc)
    if k!=105:
        old=unpack(previous[105][0])
        need(enc(old['device_capacity'])==enc(doc['device_capacity']),'same capacity')
    if k==105:result=verify105.audit(blob)
    elif k==116:result=supplement(doc)
    else:
        need(base64.b64decode(doc['validation'],validate=True)==previous[105][0],'embedded validation')
        result=screens()[k][1].audit(blob)
    return dict(policy=result,board=checks,transfers=info['transfers'])
def verify_all(pairs):
    need(105 in pairs and set(pairs)<=set(ORDER),'stage set')
    return {k:review(k,pairs[k],pairs) for k in ORDER if k in pairs}
def paths(base,k):
    stem='stage'+str(k)
    return [base/(stem+s) for s in ['.json.gz','.evidence.json.gz','.private']]
def files(base,stages=None):
    if stages is None:stages=[k for k in ORDER if paths(base,k)[0].is_file()]
    return {k:[v.read_bytes() for v in paths(base,k)[:2]] for k in stages}
def link(scope,base,k,pair):
    guard.link(scope,paths(base,k)[2],'R118/'+str(k),pair)
def same(scope,base,k,pair):
    guard.verify(scope,paths(base,k)[2],'R118/'+str(k),pair)
def audit(base,scope=None,stages=None):
    records=files(base,stages)
    if scope is not None:
        for k,pair in records.items():same(scope,base,k,pair)
    return verify_all(records)
def summary(k,report):
    z=report['policy']
    x=dict(stage=k,actual=report['transfers'],polls=report['board']['polls'])
    if k in (106,113):
        x.update(candidates=z['results']['candidates'],timing_usable=z['timing_usable'],event_excess=z['event_excess'])
    else:x['verified_words']=z['output_words']
    return x
if __name__=='__main__':
    need(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,'one offline folder')
    for k,v in audit(Path(sys.argv[1])).items():print(enc(summary(k,v)).decode())
