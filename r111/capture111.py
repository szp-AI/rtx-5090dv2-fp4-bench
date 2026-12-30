"""Apply the independent overlap diagnostic after a full R110 review of an R103 file."""
from pathlib import Path
import sys,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit111 import ROOT,enc,digest,need,measure
R110='e610fd74e7810b2a6472c292ac52646546b9e97f727996a4b6e12f2a7943841c'
base=ROOT/'r110'
index=(base/'SHA256SUMS').read_bytes()
need(digest(index)==R110,'clock review version')
for line in index.decode('ascii').splitlines():
    h,k=line.split('  ');f=base/k
    need(f.name==k and f.is_file() and not f.is_symlink() and digest(f.read_bytes())==h,'dependencies')
sys.path.insert(0,str(base))
import audit110 as clock
def extract(doc,previous):
    q=previous['result'];cap=doc['probe_capacity']['paired']['2']
    need(cap==6 and len(q['checks'])==148,'paired program')
    rows=[]
    for v in q['checks']:
        i=v['ordinal'];r=doc['rows'][i];m=r['markers']
        need(r['tag']==v['tag'] and r['warps']==2,'tag')
        metrics=None
        if m['unresolved']==0:
            try:
                s=measure(m,2,cap)
                metrics={k:dict(peak=u['metrics']['envelope']['peak'],
                    live_slots=u['metrics']['warp']['peak'],all_start_slots=u['simultaneous_start']['peak'],
                    block_first_end=u['metrics']['through_first_end']['peak'],
                    largest_overlap_ns=u['metrics']['envelope']['longest_ns']) for k,u in
                    [('outer',s['outer']),('inner',s['inner'])]}
            except ValueError as e:
                if str(e) not in ('common warp window','contraction preserves order'):raise
        rows.append([i,r['phase'],r['tag'],v['joint_eligible'],metrics])
    return dict(source=q['source'],capacity_blocks=cap,capacity_warps=2*cap,measures=rows,
        unclassified=sum(r[-1] is None for r in rows),
        pm_counts=[q['permitted_pm'],q['robust']],residency_claim=False)
def review(blob):
    q=clock.verify(blob)
    return dict(clocks=q,overlap=extract(json.loads(gzip.decompress(blob)),q))
def sample():
    import test103,base64
    d=test103.simulate()
    raw=gzip.compress(enc(dict(d,fixture=True)),mtime=0,compresslevel=2)
    prior=clock.span.base.check(d);prior['sha256']=digest(raw)
    middle=clock.span.screened(d,prior)
    q=dict(legacy=prior,revised=middle,result=clock.process(raw,d,prior,middle))
    v=extract(d,q)
    need(v['unclassified']==0 and all(r[4]['inner']['peak']==6 and
        r[4]['outer']['live_slots']==12 for r in v['measures']),'synthetic packing')
    try:review(raw)
    except ValueError:pass
    else:raise AssertionError('test input accepted')
    return dict(fixture=True,source=base64.b64encode(raw).decode('ascii'),clocks=q,overlap=v)
if __name__=='__main__':
    need(len(sys.argv)==2,'record or --pipe')
    print(enc(sample() if sys.argv[1]=='--pipe' else review(Path(sys.argv[1]).read_bytes())).decode())
