"""Apply the R107 scoring rules, R115 joint timeline, R123 rotation and R122 joint identity counts."""
from pathlib import Path
import sys,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents124 import counts,HERE,ROOT,LOCKS,g,rotor,prior,order,a,f,need,enc,sha,control,epoch117
import queue124 as bridge
FILES=('parents124.py','queue124.py','audit124.py','run124.py')
def policy():
    return dict(locks=LOCKS,parent=prior.load(),index1=list(rotor.ORDER),rotation={str(k):v for k,v in rotor.Q.items()},
        sources={k:sha((HERE/k).read_bytes()) for k in FILES},shared_limit=1,marker_period=12,
        direct_compute_stages=[106,113],require_for_these=[105,116],idle_samples=12)
def load():
    raw=(HERE/'policy124.json').read_bytes()
    need(enc(policy())+b'\n'==raw,'published protocol')
    return sha(raw)
def verified(current):
    reports=control.verify_all(current)
    for k,(blob,meta) in current.items():
        need(counts.gate(blob,meta,control.unpack)==reports[k]['board'],'R122 coverage')
    return reports
def screens(base,files,scope=None):
    locked={}
    need(106 not in files and 113 not in files,'use the local evidence folder for current profiles')
    if base:
        current=control.files(base)
        reports=verified(current)
        need({105,116}<=set(reports) and {106,113}&set(reports),'complete validation and screen')
        for k,pair in current.items():
            if scope is not None:control.same(scope,base,k,pair)
            locked[str(k)]=[sha(b) for b in pair]
            if k in (106,113):files[k]=pair[0]
    if not files:return None,None,locked
    decision,details=g.assess(files)
    return decision,details,locked
def match(receipt,desc,rows):
    if desc is None:
        need(receipt is None,'extra prefix')
        return None
    need(type(receipt) is dict and set(receipt)=={'description','marks'} and
        enc(receipt['description'])==enc(desc)==enc(g.describe(desc['label'])),'description')
    entries=receipt['marks'];m=desc['fold']
    need(type(entries) is list and len(entries)==len(rows)>0,'count')
    count,amount=desc['copies'],desc['bytes']
    last=total=0
    for i,(row,item) in enumerate(zip(rows,entries,strict=True)):
        rot=rotor.rotation(m,i)
        need(type(item) is list and len(item)==7 and all(type(n) is int and 0<=n<2**53 for n in item)
            and item[:5]==[i,rot,bridge.marker(i),count,amount],'rotation or timing shape')
        lo,hi=item[-2:]
        need(max(row[6],last)<=lo<hi<=row[7],'timed receiver interval')
        last=row[7];total+=hi-lo
    n=len(entries)
    distinct=len({(i%12,w[1]) for i,w in enumerate(entries)})
    need(not m or distinct==min(n,360),'phase coverage')
    return dict(label=desc['label'],copies=n*count,checked_bytes=n*amount,check_ns=total,
        records=n,marks=sha(enc(entries)),rotation_count=len({w[1] for w in entries}),phase_pairs=distinct)
def check(doc,records,decision,series,sources,previous=None,simulated=False):
    d=doc.copy()
    receipt=d.pop('prefix');ident=d.pop('identity')
    need(enc(d.pop('screen_records'))==enc(sources),'screen evidence')
    host=d['mode']=='rehearsal'
    if host:
        need(ident is None and not sources and decision is None and type(receipt) is dict,'host')
        desc=g.describe(receipt['description']['label'])
    else:
        need(decision is not None and decision['selected'] is not None and
            decision['ranked'][0]==decision['selected'],'screen selection')
        entry=decision['selected'];desc=entry['prefix']
        if desc is not None:
            need(enc(entry['executable'])==enc(g.r.identity(106,'c31')) and
                entry['rank'][3:]==[113,desc['label']],'selected prefix')
        for k in [106,113]:
            if str(k) in decision['sources']:
                need(str(k) in sources and sources[str(k)][0]==decision['sources'][str(k)] and
                     {'105','116'}<=set(sources),'validation association')
    report=a.check(d,records,decision,series,previous,simulated)
    rows=d['segment']['rows']
    report['prefix']=match(receipt,desc,rows)
    report['joint']=None if host else order.require(rows,d['segment']['decisions'][-1])
    report['identity']=None if host else counts.audit(ident,d)
    report['screens']=sources
    if previous:need(enc(previous['screens'])==enc(sources),'pilot evidence changed')
    return report
def evaluate(blob,plans,raw,decision,series,sources,previous=None):
    plain=gzip.decompress(blob)
    d=json.loads(plain)
    need(enc(d)==plain,'canonical bytes')
    _,_,record=f.assemble(plans,raw,d['mode'])
    value=check(d,record,decision,series,sources,previous)
    return dict(value,source=sha(blob))
if __name__=='__main__':
    need(sys.argv[1:] in (['--write'],['--verify']),'action')
    if sys.argv[1]=='--write':
        with (HERE/'policy124.json').open('xb') as f0:f0.write(enc(policy())+b'\n')
    print('R124',load())
