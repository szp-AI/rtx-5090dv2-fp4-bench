"""Carry the byte-domain fix into the primary queue, retaining R124 scoring and R131 priority."""
from pathlib import Path
from hashlib import sha256
from types import SimpleNamespace
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r146').is_dir() else HERE.parent/'release'
MANIFEST='41c495a753dc2dad8857f4ef212fae9bb75d9256f162a6e9c5b84e9cf4d1b8be'
def sha(s):return sha256(s).hexdigest()
def need(ok,k):
    if not ok:raise ValueError(k)
def lock():
    folder=ROOT/'r146'
    m=folder/'SHA256SUMS'
    need(not folder.is_symlink() and not m.is_symlink() and sha(m.read_bytes())==MANIFEST,'R146 manifest')
    for line in m.read_text('ascii').splitlines():
        h,f=line.split('  ')
        need(Path(f).name==f and not (folder/f).is_symlink() and sha((folder/f).read_bytes())==h,'R146 file')
lock()
sys.path.insert(0,str(ROOT/'r146'))
import base146 as parent,run146 as paired
from base146 import r,view,events,b,marker,z,enc,f
from run146 import new,marker as reservation,prior_lock
g=r.g
audit=r.audit
def spec():
    lock()
    return dict(version=147,parent=MANIFEST,reference=parent.version(),policy=audit.load(),body=marker.proof(),
         files={f:sha((HERE/f).read_bytes()) for f in ('base147.py','queue147.py','run147.py')},
         shared=['R115-pilot.lock','R115-duration.lock'],first=[106,101,113,96,93],rate=1,pad_ps=2000000)
def version():
    data=(HERE/'policy147.json').read_bytes()
    need(enc(spec())+b'\n'==data,'policy')
    return sha(data)
def gather(x):
    # Keep decision, raw inputs, and protected acquisition proofs associated.
    profile=view.local(SimpleNamespace(family=134,prior=x.prior,local=None,binding=x.binding))
    main=profile['prior']['legacy']
    summary,_=events.read(main)
    records={v['stage']:v['pair'] for v in main['records']}
    need(list(records)==summary['order'],'stage order')
    winner=summary['selected_stage']
    proofs=[sha(enc(profile))]
    sources={str(k):records[k][0] for k in (106,113) if k in records}
    extra={}
    if 'trial' in records:
        extra[101]=view.split.r.paths(x.prior[1],'trial')[0].read_bytes()
        sources['101']=records['trial'][0]
    need(bool(x.local)==(winner is None),'missing supplemental screen or prior winner')
    if x.local:
        tile=view.local(SimpleNamespace(family=139,prior=None,local=x.local,binding=x.binding))
        proofs.append(sha(enc(tile)))
        approved=b.tiles.verify(x.local,x.binding)
        need([row[:4] for row in approved['records'][1:]]==tile['prior']['legacy'],'R139 link')
        winner=approved['selected_stage']
        if winner is None:return None
        need(winner in (93,96),'tile winner')
        for i,k in enumerate((97,96)):
            extra[k]=b.tiles.paths(x.local,k)[0].read_bytes()
            sources[str(k)]=approved['records'][i][1]
        if winner==93:
            extra[93]=[b.tiles.paths(x.local,k)[0].read_bytes() for k in (83,'matched','drawn')]
            sources['93']=[row[1] for row in approved['records'][2:]]
    scope=r.bind117.Scope(x.binding)
    choice,details,locked=audit.screens(x.prior[0],extra,scope)
    scope.final()
    need(enc(choice['sources'])==enc(sources) and locked=={str(k):v for k,v in records.items() if type(k) is int},'raw commitments')
    picked=choice['selected'];which=101 if winner=='trial' else winner
    need(which in (106,101,113,96,93) and picked is not None and picked==choice['ranked'][0] and picked['rank'][3]==which,'first admission')
    return choice,details,dict(locked,profiles=proofs)
def extra_clock(doc):
    # R124 verifies the joint timeline. Also check that every clock can be
    # obtained by rounding binary32 milliseconds and fits the same local device clock.
    rows=doc['segment']['rows']
    count=0;max_residual=0
    for row in rows:
        dt=row[8:]
        need(len(dt)==6 and all(type(n) is int and (n==0 or parent.t.ms137.possible(n)) for n in dt),'event conversion')
        residual=abs(sum(dt[:5])-dt[5])
        need(residual<=6000,'device additivity')
        count+=6;max_residual=max(max_residual,residual)
    return dict(events=count,largest_ns=max_residual)
if __name__=='__main__':
    need(sys.argv[1:] in (['--create'],['--verify']),'action')
    if sys.argv[1]=='--create':
        with (HERE/'policy147.json').open('xb') as out:out.write(enc(spec())+b'\n')
    print('R147',version())
