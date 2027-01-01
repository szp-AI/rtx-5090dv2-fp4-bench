"""Load the existing sessions once, with their original one-shot marker directories."""
from pathlib import Path
from hashlib import sha256
import sys
HERE=Path(__file__).resolve().parent
WORK=HERE.parent
ROOT=WORK if (WORK/'r126').is_dir() else WORK/'release'
PINS={101:'cb8fbf1e0ee78cc6a218abcfdaa533d4f1072dcae44145c6829d819aab5db28e',
      106:'eec1f5f398c7a77feb3ed2518ddc8408e5ee0a6d4892a8d066a10533bcbdb4a8',
      113:'9e03c4baf2e0bbf501d1b747ba3abe1b1ffa247523b1028bdc424659a63d225a',
      118:'2e7bcedf8515e1a8df5697f40c7c74e2a35520b9047dbbaf2b4e85130838cccc',
      126:'220441062d8f74f6437280d3d00bd8e8db81510c599095ceadcee840b127a05b'}
NAMES={101:'parts101',106:'chain106',113:'return113',118:'session118',126:'sum126'}
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(x):return sha256(x).hexdigest()
def pin(j):
    d=ROOT/('r'+str(j))
    f=d/'SHA256SUMS'
    need(not d.is_symlink() and not f.is_symlink() and sha(f.read_bytes())==PINS[j],'manifest')
    out={}
    for s in f.read_text('ascii').splitlines():
        h,name=s.split('  ')
        path=d/name
        need(Path(name).name==name and name not in out and not path.is_symlink() and sha(path.read_bytes())==h,'source')
        out[name]=h
    return out
def roots():
    local={j:WORK/v for j,v in NAMES.items()}
    live=[p.is_dir() for p in local.values()]
    need(all(live) or not any(live),'partial working set')
    p=local if all(live) else {j:ROOT/('r'+str(j)) for j in PINS}
    for j,d in p.items():
        seals=pin(j)
        need(not d.is_symlink() and {u.name for u in d.glob('*.py')}=={n for n in seals if n.endswith('.py')},'source set')
        for name,h in seals.items():
            if name.endswith(('.py','.json')):
                need(not (d/name).is_symlink() and sha((d/name).read_bytes())==h,'private source')
    return p
P=roots()
sys.path.insert(0,str(P[101]))
import plan101
sys.path.insert(0,str(P[118]))
import session118 as large
sys.path.insert(0,str(P[126]))
import session126 as split,gate126
a,b=large.h,split.h
enc=a.enc
def check():
    need(roots()==P=={101:b.CASES,106:a.A,113:a.B,118:a.HERE,126:b.HERE},'working folders')
    need(a.ROOT==b.ROOT==ROOT and plan101 is b.schedule and a.bind117.Scope is b.paired.epoch.Scope,'module identity')
    need(a.s.p.scales.p.numeric95 is b.schedule.old.numeric95 and a.s.p.scales.p.probe is b.schedule.old.probe,'input code')
    need(a.plans is b.runner.plans and a.helper is b.runner.helper and a.suitectx is b.runner.suitectx,'profiler API')
    need(list(large.r.ORDER)==[105,116,106,113] and list(split.r.ORDER)==['basis','partial','trial'],'stages')
    need(b.location()==P[101] and a.folder(106,'chain106')==P[106] and a.folder(113,'return113')==P[113],'markers')
    for j in a.LOCKS:a.pin(j)
    b.check()
    for j,names in [(101,'plan101 proof101 route101 run101 study101 verify101'),
                    (106,'plan106 run106 study106'),(113,'plan113 run113 study113'),
                    (118,'session118 inputs118 core118 review118 receiver118'),
                    (126,'session126 parents126 core126 review126 plan126 gate126')]:
        for name in names.split():
            need(Path(sys.modules[name].__file__).resolve()==P[j]/(name+'.py'),'import location')
    return large.r.programs(),split.r.programs()
check()
def markers():
    need(all(P[j]==WORK/name for j,name in NAMES.items()),'device requires original private working folders')
    return [P[n]/('used%d.lock'%n) for n in (106,101,113)]
def fresh():
    for lock in markers():need(not lock.exists() and not lock.is_symlink(),'prior draw')
    large.check_gates(106);large.check_gates(113);split.check_gates('trial')
