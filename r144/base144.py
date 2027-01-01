"""Recheck the exact R97/R96 numerical witness before accepting independent-stream timings."""
from pathlib import Path
from hashlib import sha256
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r143').is_dir() else HERE.parent/'release'
MANIFEST='15912309d92ad375d3740ecfe2f1294d08f227c36562605b8cc19f514129e4b8'
def sha(b):return sha256(b).hexdigest()
def need(ok,label):
    if not ok:raise ValueError(label)
def lock():
    f=ROOT/'r143'
    path=f/'SHA256SUMS'
    need(not f.is_symlink() and not path.is_symlink() and sha(path.read_bytes())==MANIFEST,'comparison lock')
    for line in path.read_text('ascii').splitlines():
        digest,k=line.split('  ')
        need(Path(k).name==k and not (f/k).is_symlink() and sha((f/k).read_bytes())==digest,'source bytes')
lock()
sys.path.insert(0,str(ROOT/'r143'))
import plan143 as p,submit143 as sub,judge143 as score
from plan143 import enc,original as t
sys.path[:0]=[str(ROOT/'r140'),str(ROOT/'r139')]
import inputs139 as prep,review139 as tiles,receive139 as rx,base140 as u
need(all(Path(m.__file__).resolve().parent==ROOT/('r'+str(k)) for m,k in (
    (p,143),(sub,143),(score,143),(u,140),(t,139),(tiles,139),(prep,139),(rx,139),(t.u,61))),'module paths')
PLAN=p.verify()
BOARD=t.a.guard
LARGE=t.large
NAMES=(p.BASE,*p.HIGH)
def sources():
    lock();p.locked()
    return {name:sha((HERE/name).read_bytes()) for name in
            ('base144.py','review144.py','load144.py','session144.py')}
def prerequisite(folder,binding):
    need(folder.is_dir() and not folder.is_symlink(),'R139 inputs')
    review=tiles.verify(folder,binding)
    need(review['selected_stage'] is None and review['selection'] is None and review['order'][:2]==[97,96],
         'no supplemental selection')
    inputs={}
    for k,h,meta,_,_ in review['records'][:2]:
        path=tiles.paths(folder,k)[0]
        raw=path.read_bytes()
        need(not path.is_symlink() and sha(raw)==h,'source changed')
        inputs[k]=LARGE.r.unpack(raw)
    caps={k:inputs[97]['device_capacity'][k] for k in NAMES}
    need(all(inputs[96]['device_capacity'][k]==caps[k] for k in NAMES),'same occupancy')
    return dict(sha=sha(enc(review)),links=[row[:3] for row in review['records']],capacity=caps)
def asset(index,lane):return (128+(index*4+lane)%120)
def expected_counts():
    return dict(uploads=18,verified=36,batches=p.COUNT,results=p.COUNT*4,words=p.COUNT*4*p.WORDS,
                guard_fills=p.COUNT*4,body_fills=p.COUNT*4,returned=p.COUNT*4*sub.STRIDE)
def design(index,phase,i,tag):
    jobs=p.jobs(tag);ids=p.bundle(i)
    return dict(phase=phase,index=i,tag=tag,bundle=ids,jobs=jobs,slot=index,
                guards=[asset(index,j) for j in range(4)],rounds=1 if i==0 else 32768)
