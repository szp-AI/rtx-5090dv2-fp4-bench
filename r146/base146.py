"""Require complete local validation on the same card before a continuous two-stream run."""
from pathlib import Path
from hashlib import sha256
from types import SimpleNamespace
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r145').is_dir() else HERE.parent/'release'
LOCKS={'114':'13f9cefd7e71b4c51c81faa479d92ce2f7dd01aa6014eeccabaccd7edeea93e5','142':'3cda67745ec5297223c97183c92fbf749d0fb320caddea2e83e602c8afdfccf4','145':'3db7a9c3557f1e9f533c2a351b7206fc168b9a303d0222295e28661696956695'}
def need(ok,label):
    if not ok:raise ValueError(label)
def sha(x):return sha256(x).hexdigest()
def pins():
    for k,h in LOCKS.items():
        folder=ROOT/('r'+k)
        m=folder/'SHA256SUMS'
        need(not folder.is_symlink() and not m.is_symlink() and sha(m.read_bytes())==h,'source manifest')
        for row in m.read_text('ascii').splitlines():
            digest,f=row.split('  ')
            need(Path(f).name==f and not (folder/f).is_symlink() and sha((folder/f).read_bytes())==digest,'parent bytes')
pins()
sys.path.insert(0,str(ROOT/'r145'))
import base145 as z,audit145 as audit
from base145 import f,r,t,p,enc,b,local
sys.path.insert(0,str(ROOT/'r142'))
sys.path.insert(0,str(HERE))
import view142 as view,events134 as events,marker146 as marker,inside146 as inside
need(all(Path(m.__file__).resolve().parent==ROOT/('r'+str(k)) for m,k in [
    (z,145),(audit,145),(view,142),(events,134),(r,124),(t.u,61),(r.prior_runner.streaming,74)]),'source folder')
ORDER=[105,116,106,'basis','partial','trial',113]
def policy():
    pins()
    return dict(version=146,parents=LOCKS,queue=z.load(),order=ORDER,shared=['R115-pilot.lock','R115-duration.lock'],
        packet=['high','q0','high','high'],streams=[0,1,0,0],body=marker.proof(),device_guard=[150,105],joint_slots=2,
        files={f:sha((HERE/f).read_bytes()) for f in ('base146.py','marker146.py','inside146.py','driver146.py','run146.py')})
def version():
    blob=(HERE/'policy146.json').read_bytes()
    need(blob==enc(policy())+b'\n','queue policy')
    return sha(blob)
def select(score,caps,receipt):
    need(score['eligible'] is True and score['admissible'] is True and score['candidate'] in p.HIGH,'no dual promotion')
    name=score['candidate']
    return dict(profile=z.profile(name,{k:caps[k] for k in (name,p.BASE)}),evidence=sha(enc(receipt)))
def previous(x):
    # R142 includes complete R131, R134, R137 clock conversion, R139 and R140 checks.
    profiles=[view.local(SimpleNamespace(family=k,prior=x.prior,local=x.local,binding=x.binding)) for k in (134,139)]
    main,tiles=[v['prior']['legacy'] for v in profiles]
    summary,_=events.read(main)
    need(summary['order']==ORDER and summary['selected_stage'] is None and all(
         v['usable'] is True for v in main['records'] if v['stage'] in (106,'trial',113)),'earlier selection or invalid timing')
    witness=b.prerequisite(x.local,x.binding)
    need([v[:3] for v in tiles]==witness['links'][1:],'tile evidence')
    dual=local.inspect_local(x.pair,x.binding,witness)
    primary,seal,report=local.paths(x.pair)
    need(not report.is_symlink() and report.read_bytes()==enc(dual)+b'\n' and
         set(x.pair.iterdir())=={primary,seal,report} and dual['health']['valid'] is True,'saved R144 decision')
    bound=primary.read_bytes()
    need(sha(bound)==dual['raw'],'R144 source changed')
    margins=inside.verify(b.LARGE.r.unpack(bound)['rows'])
    scope=r.bind117.Scope(x.binding)
    trial=view.split.r.paths(x.prior[1],'trial')[0].read_bytes()
    files={101:trial,97:b.tiles.paths(x.local,97)[0].read_bytes(),96:b.tiles.paths(x.local,96)[0].read_bytes()}
    if witness['links'][-1][0]=='drawn':
        files[93]=[b.tiles.paths(x.local,k)[0].read_bytes() for k in (83,'matched','drawn')]
    earlier,_,locked=r.audit.screens(x.prior[0],files,scope)
    scope.final()
    sources=earlier['sources']
    hashes={d['stage']:d['pair'] for d in main['records']}
    need(earlier['selected'] is None and not earlier['ranked'] and
         locked=={str(k):hashes[k] for k in ORDER if type(k) is int},'earlier queue priority')
    joined={str(k):hashes[k][0] for k in (106,113)}
    joined['101']=hashes['trial'][0]
    joined.update({str(k):h for k,h,_ in witness['links'][:2]})
    if 'drawn'==witness['links'][-1][0]:joined['93']=[v[1] for v in witness['links'][2:]]
    need(enc(joined)==enc(sources),'no unverified files')
    evidence=dict(profiles=[sha(enc(v)) for v in profiles],standard=joined,
        witness=witness,inside=margins,dual=dual['raw'],summary=sha(enc(dual)+b'\n'))
    return select(dual['score'],witness['capacity'],evidence),evidence
if __name__=='__main__':
    need(sys.argv[1:] in (['--freeze'],['--verify']),'mode')
    if sys.argv[1]=='--freeze':
        with (HERE/'policy146.json').open('xb') as file:file.write(enc(policy())+b'\n')
    print('R146',version())
