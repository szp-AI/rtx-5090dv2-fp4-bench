"""Replay two finite matched runs, including the A/A control. No GPU calls."""
from pathlib import Path
from fractions import Fraction as F
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan73 as p, inspect70 as audit
from plan73 import encode,hexof,need,HERE,SETS,TAGS,W,OPS,N,LENGTH,COUNT
def check(doc,j,host=False):
    fixed=(HERE/'fixed73.json').read_bytes()
    key=SETS[j];policy=p.schema()
    cols='complete kind series sources fixed negative segments'.split()
    if not host:cols+='samples seen final_check after_release client_checks checkpoints rechecks end_ns'.split()
    need(set(doc)==set(cols) and doc['complete'] is True and doc['kind']==('host' if host else 'device'),'scope')
    need(doc['series']==key and doc['sources']==p.sources() and doc['fixed']==hexof(fixed) and doc['negative']==13,'program')
    _,logs=p.fixture(p.fixture_bytes()[j],j)
    parts=doc['segments']
    jobs=policy['groups'][key]
    audit.check_parts(parts,jobs[:4] if host else jobs,{'deferred':policy['tests']},logs,host)
    if host:return dict(checked=4*N*W,category='host')
    m=audit.monitors(doc,parts)
    eligible=m['energy']['consistent'] is True and m['energy']['enough_coverage'] is True
    return dict(checked=COUNT*W,category='device',overlap=m['energy']['wall_ns'],
        meter=m,eligible=eligible,sha_fixed=doc['fixed'])
def totals(parts):
    t=sum(q['end_ns']-q['start_ns'] for q in parts)
    m=sum(q['units'] for q in parts)
    cores=sum(row[10] for q in parts for row in q['rows'])
    intervals=sum(q['rows'][-1][5]-q['rows'][0][5] for q in parts)
    count=m-len(parts)
    need(count>0 and m==len(parts)*LENGTH and min(cores,t,intervals)>0,'work')
    def tops(n,ns):return float(F(n*OPS,1000*ns))
    return dict(jobs=m,ns=t,kernel=cores,returns=intervals,wall_TOPS=tops(m,t),
        event_TOPS=tops(m,cores),interval_TOPS=tops(count,intervals))
def compare(records,metered):
    need(len(records)==2 and type(metered) is bool,'sets')
    policy=p.schema()
    by={k:[] for k in TAGS}
    for j,parts in enumerate(records):
        need([q['run'] for q in parts]==policy['groups'][SETS[j]][4:],'order')
        for q in parts:by[q['run'][3]].append(q)
    profiles={};period={}
    for k,v in by.items():
        need(len(v)==8 and [q['run'][4] for q in v]==[q['run'][4] for q in by['base']],'pairing')
        profiles[k]=[totals(a) for a in [v,v[:4],v[4:]]]
        period[k]=[q['end_ns']-q['start_ns'] for q in v]
    b=period['base'];a=period['aa']
    both=[x+y for x,y in zip(b,a,strict=True)]
    groups=[range(8),range(4),range(4,8)]
    def agg(v,g):return sum(v[i] for i in g)
    aa=[F(agg(b,g),agg(a,g)) for g in groups]
    trust=all(max(z,1/z)<=1+F(policy['calibration_bp'],10000) for z in aa)
    tests={};kept=[];lowest={}
    for k in policy['tests']:
        denom=[2*t for t in period[k]]
        ratios=[F(agg(both,g),agg(denom,g)) for g in groups]
        floor=min(F(sum(both)-x,sum(denom)-y) for x,y in zip(both,denom,strict=True))
        wins=sum(x>y for x,y in zip(both,denom,strict=True))
        right=all(z>1+F(policy['improvement_bp'],10000) for z in ratios) and floor>1 and wins>=policy['wins']
        if right:kept.append(k)
        lowest[k]=min(ratios[1:])
        tests[k]=dict(ratios=list(map(float,ratios)),leave_min=float(floor),wins=wins,performance=right,
            times=period[k],faster_than_both=sum(2*min(x,y)>t for x,y,t in zip(a,b,denom,strict=True)))
    winner=None
    if trust and metered and kept:
        winner=max(kept,key=lowest.get)
        if len(kept)==2 and abs(lowest['late']-lowest['both'])<=F(policy['indifference_bp'],10000):
            winner=policy['tie_breaker']
    return dict(performance=tests,totals=profiles,control_ratios=list(map(float,aa)),control_ok=trust,
        timing_ok=metered,chosen=winner,eligible=kept if trust and metered else [],
        control_ns=dict(base=b,aa=a),words=COUNT*W*2,scored=8*4*LENGTH,duration=None)
def evaluate(pair):
    auditlog={};rows=[]
    need(len(pair)==2,'runs')
    for j,b in enumerate(pair):
        raw=gzip.decompress(b);doc=json.loads(raw);need(encode(doc)==raw,'encoding')
        review=check(doc,j)
        review['sha256']=hexof(b);auditlog[SETS[j]]=review
        rows.append(doc['segments'][4:])
    return dict(runs=auditlog,summary=compare(rows,all(z['eligible'] for z in auditlog.values())))
if __name__=='__main__':
    need(len(sys.argv)==3,'two files')
    print(encode(evaluate([Path(z).read_bytes() for z in sys.argv[1:]])).decode())
