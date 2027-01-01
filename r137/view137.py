"""Publish relative clocks and fixed counters only. Machine bindings remain local."""
from pathlib import Path
import argparse,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import session137 as session,review137 as review,plan137 as p
from base137 import need,sha,enc,sources,evidence,large,a,classic as c,old
COLUMNS='phase index slot tag include_start begin_ns submit_ns submitted_ns end_ns checked_ns event_ns wall_ns inside_ns launches submissions graph_index words grid nt'.split()
def project(doc,out,kind,identity):
    counters=[]
    for j,g in enumerate(p.profiles()):
        r=doc['rows'][p.PROFILE+j*16:p.PROFILE+(j+1)*16]
        cs=old.counters(g,doc['groups'][j],r)
        counters.append([[int(v) for v in row] for row in cs])
    electric=out['electrical']
    observed=dict(gap_ns=out['gap_ns'],enough_coverage=electric['enough_coverage'],consistent=electric['consistent'])
    q=dict(schema=137,kind=kind,source=identity,review=doc['previous']['review'],code=doc['code'],plan=doc['plan'],
        setup=doc['setup'],columns=COLUMNS,vectors=[[v[t] for t in COLUMNS] for v in doc['rows']],
        draws=doc['draws'],nomination=doc['nominated'],observed=observed,metrics=c.columns('EATRW'),counts=counters)
    q['computed']={k:out[k] for k in ('timing_usable','results','setup','by_clock','words','hardware_tensor',
                                     'range_count','duration_result','independent_randomness_verified')}
    q['computed']['totals']={t:[int(d['counts'][s]) for s in 'EATRW'] for t,d in out['counters'].items()}
    need(all(all(0<n<2**53 for n in row) for row in q['computed']['totals'].values()),'safe totals')
    return q
def local(x):
    markers=sources()
    prev=evidence(*x.prior,x.binding)
    scope=a.bind117.Scope(x.binding)
    path=x.local/'screen137.json.gz'
    need(not path.is_symlink(),'raw path')
    blob=path.read_bytes()
    d=large.r.unpack(blob)
    report=session.verify_local(x.local,scope,prev)
    expected=review.audit(d,prev)
    need(enc(report)==enc(expected) and blob==path.read_bytes() and markers==sources(),'original source')
    scope.final()
    return project(d,report,'local review',sha(blob))
def trial(i):
    from fixture137 import fixture
    z=fixture(i)
    return project(z,review.audit(z),'synthetic',None)
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    g=ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--local',type=Path)
    g.add_argument('--synthetic',type=int,choices=range(8))
    ap.add_argument('--binding',type=Path)
    ap.add_argument('--prior',type=Path,nargs=2)
    ap.add_argument('--save',type=Path)
    x=ap.parse_args()
    if x.local:
        need(x.prior and x.save and x.binding and not x.save.is_symlink(),'private source and new export')
        q=local(x)
        large.write(x.save,enc(q)+b'\n')
        need(x.save.read_bytes()==enc(q)+b'\n','output bytes')
        print('Graph screen only',q['computed']['results']['qualified'],'No continuous result')
    else:
        need(not (x.prior or x.binding or x.save),'synthetic output to pipe only')
        print(enc(trial(x.synthetic)).decode())
if __name__=='__main__':cli()
