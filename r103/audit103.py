"""Reconstruct per-batch exposure and all counter series from a complete capture."""
from pathlib import Path
import sys,gzip,json,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan103 as p,align103 as calc
from plan103 import digest,enc,need,NAMES,s,audit75,SHOTS,WORDS
from align103 import nat
import record75 as rec,paired75,clients
def sha(s):return type(s) is str and re.fullmatch('[0-9a-f]{64}',s)
def catalogue(doc):
    need(set(doc)=={'pm','ranges'},'catalogue')
    for r in doc.values():
        need(set(r)=={'count','digest','issued','properties'} and sha(r['digest']) and nat(r['count'])
             and r['count']>len(r['issued'])>0 and set(r['properties'])==set(NAMES),'catalog')
        need(sorted(set(r['issued']))==r['issued'] and NAMES[3] in r['issued'] and
             all(re.fullmatch('[a-zA-Z0-9_]+',k) and ('issued' in k or ('tensor' in k and 'issue' in k))
             for k in r['issued']),'issues')
        for v in r['properties'].values():
            need(set(v)=={'description_digest','scope','unit_digest','dimension_digest'}
                and nat(v['scope']) and v['scope'] in (0,1)
                and all(sha(x) for k,x in v.items() if k!='scope'),'property')
def validate_rows(rows,p):
    need(type(rows) is list and len(rows)==296,'rows')
    z=0;launches=0
    for r,plan in zip(rows,p['schedule'],strict=True):
        need(set(r)==set('phase index side pos tag count launches grid mode warps markers include_start begin_ns end_ns checked_ns event_ns wall_ns with_checks_ns words errors boundaries'.split()),'row schema')
        need(all(type(v) is int and -1<=v<2**53 for k,v in r.items() if k not in ('tag','phase','boundaries','markers')),'types')
        need([r[k] for k in ('phase','index','side','pos','tag')]==plan,'order')
        fn,n,g,w,mode=s.spec(r['tag'])
        need([r['launches'],r['grid'],r['mode'],r['warps']]==[n,g,mode,w] and
             n*g*w==8160 and r['count']==SHOTS,'work items')
        start,left,right,end=[r[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need(z<start<left<right<end<116*10**9 and right-left==r['wall_ns']<1400*10**6 and
             end-start==r['with_checks_ns'] and 0<r['event_ns']<1200*10**6 and
             999*r['event_ns']<=1000*(right-left)+2000000,'brackets')
        need(start<110*10**9 and r['boundaries'] is True and r['words']==4*WORDS and r['errors']==0,'comparison')
        need(fn=='paired' and n==1 and g==4080 and w==2,'program')
        if mode<2:need(r['markers'] is None,'disabled markers')
        else:
            need(type(r['markers']) is dict,'markers')
            rec.summarize(r['markers'],2,r['event_ns'],r['wall_ns'],mode==3)
        z=end;launches+=n
    need(launches==296,'submissions')
    return launches

def analyze(doc,records=None):
    spec=p.plan();rows=doc['rows'];profiles=doc['profiles']
    need(validate_rows(rows,spec)==296 and len(profiles)==96,'total')
    shape=set();out=[]
    for j,q in enumerate(profiles):
        a,x,b=rows[8+3*j:11+3*j]
        need(a['phase']==b['phase']=='plain' and x['phase']=='pm' and
            a['tag']==b['tag']==x['tag']==q['tag'] and a['index']==b['index']==x['index'] and q['ordinal']==9+3*j,'triple')
        info=calc.one(q,x,records)
        out.append(info)
        shape.add((q['period'],q['cap'],q['bytes']))
    need(len(shape)==1,'configuration change')
    profiles=[q for q in out if q['alignment'] is not None]
    need(len(profiles)==48,'marked')
    exact=sum(bool(q['alignment']['allocation']) for q in profiles)
    return dict(verified_pm=len(out),matched_clocks=exact,marked=len(profiles),series=out,
        static_words=len(rows)*SHOTS*WORDS,counts_verified=p.TOTAL*len(out),
        information=calc.report(out,rows),summary_hash=digest(enc(out)),continuous=None)

def check(doc,records=None):
    need(set(doc)==set('plan code hardware_inputs host host_size catalog configuration rows profiles complete uploads final_inputs device_capacity probe_capacity samples seen final_check after_release checkpoints rechecks end_ns client_checks paired_queries'.split()),'fields')
    spec=p.plan()
    need(doc['complete'] is True and doc['code']==p.sources() and doc['plan']==digest(enc(spec)) and
         doc['hardware_inputs']==audit75.pins(),'sources')
    catalogue(doc['host']);catalogue(doc['catalog'])
    need(all(nat(doc[k]) and 0<doc[k]<2**24 for k in ('host_size','configuration')),'configuration')
    _,images=audit75.controls();_,c,_=s.a.prior.controls()
    need(doc['uploads']==doc['final_inputs']==[v[:2] for v in c['packed']],'inputs')
    audit75.capacity(doc,images['images'])
    result=analyze(doc,records)
    rows=doc['rows']
    import review,power_interval
    coverage=review.meter(doc,rows,first=8,required=('plain','pm'))
    need(all(r['W']>0 for r in doc['samples']) and all(x['W']>0 for r in doc['rechecks'] for x in r[3:]),'power')
    checks=clients.sequence(doc);dual=paired75.verify(doc)
    power=power_interval.compare(doc['samples'],rows[8]['include_start'],rows[-1]['checked_ns'])
    m=doc['samples'][12:-1]
    gap=max(y['e1_ns']-x['e0_ns'] for x,y in zip(m,m[1:]))
    usable=power['consistent'] is True and power['enough_coverage'] is True and gap<=10**9
    result.update(gap_ns=gap,energy=power,timing_usable=usable,samples=coverage,paired=dual,
           paired_censuses=checks,device_capacity=doc['device_capacity'],probe_capacity=doc['probe_capacity'])
    return result
def audit(raw):
    uncompressed=gzip.decompress(raw);q=json.loads(uncompressed)
    need(enc(q)==uncompressed,'canonical')
    return dict(check(q),sha256=digest(raw))
if __name__=='__main__':
    need(len(sys.argv)==2,'supply one capture')
    print(enc(audit(Path(sys.argv[1]).read_bytes())).decode())