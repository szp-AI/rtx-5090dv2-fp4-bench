"""Validate every output digest, including C retention and all unbroken chains."""
from pathlib import Path
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan105 as p,paired78,clients
from plan105 import enc,need,digest,ROOT,WORDS

def check_row(q,r,x,prev):
    keys='phase index slot tag series rounds state result grid nt launches words errors boundaries include_start begin_ns end_ns checked_ns event_ns wall_ns'.split()
    need(set(keys)==set(r),'columns')
    need(all(type(v) is int and 0<=v<2**53 for k,v in r.items() if k not in
            ('phase','tag','series','state','result','boundaries')),'integer')
    need([r[k] for k in keys[:8]]==x,'program and digest')
    v=q['arms'][r['tag']]
    need([r['grid'],r['nt'],r['launches']]==[v['grid'],v['nt'],len(p.sequence(q,x))],'geometry')
    need(r['words']==WORDS and r['errors']==0 and r['boundaries'] is True,'output')
    a,b,c,e=[r[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
    need(prev<a<b<c<e<116*10**9 and a<110*10**9 and 0<c-b==r['wall_ns']<1400*10**6 and
         0<r['event_ns']<1200*10**6,'order')
    return e
def check_rows(q,doc):
    p.capacity(q,doc['device_capacity'])
    need(doc['input_readback']==[v for r in q['inputs'] for v in r],'inputs')
    rows=doc['rows'];need(len(rows)==len(q['cases'])==1543,'complete')
    prev=0
    for r,x in zip(rows,q['cases'],strict=True):prev=check_row(q,r,x,prev)
    need(sum(r['launches'] for r in rows)==4631,'launch count')
def review_run(doc):
    need(set(doc)==set('plan code complete device_capacity rows input_readback samples checkpoints end_ns rechecks seen final_check after_release paired_queries client_checks'.split()),'fields')
    q=p.schema();summary=p.manifest(q)
    need(doc['plan']==summary['plan'] and doc['code']==p.code() and doc['complete'] is True,'integrity')
    check_rows(q,doc)
    sys.path.insert(0,str(ROOT/'r61'))
    import review
    coverage=review.meter(doc,doc['rows'],first=0,required=('scale','signed','mixed','chain'))
    gap=max(y['e1_ns']-x['e0_ns'] for x,y in zip(doc['samples'][12:-2],doc['samples'][13:-1],strict=True))
    need(gap<=10**9 and all(v['W']>0 for v in doc['samples']) and
        all(v['W']>0 for r in doc['rechecks'] for v in r[3:]),'coverage or power')
    return dict(summary,programs=4,final_inputs=88,checked_initials=672,monitor=coverage,
        dual=paired78.verify(doc),pairs=clients.sequence(doc),samples=len(doc['samples']),internal_gap=gap,
        error_words=0,boundaries=True)
def audit(b):
    raw=gzip.decompress(b);d=json.loads(raw);need(enc(d)==raw,'encoding')
    return dict(review_run(d),source_sha256=digest(b))
if __name__=='__main__':
    need(len(sys.argv)==2,'numeric capture')
    print(enc(audit(Path(sys.argv[1]).read_bytes())).decode())