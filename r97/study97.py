"""Offline validation of both branches, return digests and monitor coverage."""
from pathlib import Path
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan97 as p,paired78,clients
from plan97 import enc,need,digest,ROOT,WORDS

def capacity(q,d):
    caps=d['capacity'];main=d['device_capacity']
    need(set(main)==set(q['identity']) and all(type(t) is int for t in main.values()),'modules')
    need(len(caps)==27 and all(type(t) is int for t in caps),'capacity')
    for n,(k,grid,nt) in zip(caps,q['configurations'],strict=True):
        g,m,reg,_,width=q['identity'][k]
        need(0<grid<=170*n and n*nt<=1536 and n*nt*reg<=65536 and grid*nt*width==32*32640,'eligible')
        if k not in p.SMALL:need(170*n==grid,'baseline occupancy')
        if m==nt:need(main[k]==n and grid==g,'same configuration')
def check_rows(q,doc):
    capacity(q,doc)
    need(doc['input_readback']==[v for r in q['digests'] for v in r[:2]],'input integrity')
    rows=doc['rows'];need(len(rows)==864,'complete')
    prev=0
    keys='phase index side tag count include_start begin_ns end_ns checked_ns event_ns wall_ns words errors boundaries grid nt rounds result'.split()
    for r,x in zip(rows,p.order(q),strict=True):
        need(set(keys)==set(r),'columns')
        need(all(type(v) is int and 0<=v<2**53 for k,v in r.items() if k not in ('phase','tag','result','boundaries')),'integer')
        need([r[k] for k in ('phase','index','side','tag','grid','nt','rounds','result')]==x,'launch and hash')
        need(r['count']==1 and r['words']==WORDS and r['errors']==0 and r['boundaries'] is True,'output')
        a,b,c,e=[r[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need(prev<a<b<c<e and a<100*10**9 and 0<c-b==r['wall_ns']<1400*10**6 and
           0<r['event_ns']<1200*10**6,'order')
        prev=e
def review_run(doc):
    need(set(doc)==set('plan code complete capacity device_capacity rows input_readback samples checkpoints end_ns rechecks seen final_check after_release paired_queries client_checks'.split()),'fields')
    q=p.schema()
    need(doc['plan']==digest(enc(q)) and doc['code']==p.sources() and doc['complete'] is True,'integrity')
    check_rows(q,doc)
    sys.path.insert(0,str(ROOT/'r61'))
    import review
    coverage=review.meter(doc,doc['rows'],first=0,required=('long',))
    gap=max(y['e1_ns']-x['e0_ns'] for x,y in zip(doc['samples'][12:-2],doc['samples'][13:-1],strict=True))
    need(gap<=10**9 and all(v['W']>0 for v in doc['samples']) and
        all(v['W']>0 for r in doc['rechecks'] for v in r[3:]),'coverage or power')
    return dict(calls=len(doc['rows']),words=len(doc['rows'])*WORDS,by_branch=[432*WORDS]*2,programs=15,
        configurations=27,final_inputs=32,monitor=coverage,dual=paired78.verify(doc),pairs=clients.sequence(doc),
        samples=len(doc['samples']),internal_gap=gap,error_words=0,boundaries=True,throughput=None)
def audit(b):
    raw=gzip.decompress(b);d=json.loads(raw);need(enc(d)==raw,'encoding')
    return dict(review_run(d),source_sha256=digest(b))
if __name__=='__main__':
    need(len(sys.argv)==2,'numeric capture')
    print(enc(audit(Path(sys.argv[1]).read_bytes())).decode())
