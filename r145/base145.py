"""Verified parent algorithms for a continuous double-stream campaign."""
from pathlib import Path
from hashlib import sha256
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r144').is_dir() else HERE.parent/'release'
MANIFEST='aeb5be900f3fecd34be2955001bf207aa1e7c2d295882829c2e8ec18eb310699'
def need(ok,name):
    if not ok:raise ValueError(name)
def sha(v):return sha256(v).hexdigest()
def pin():
    folder=ROOT/'r144'
    path=folder/'SHA256SUMS'
    need(not folder.is_symlink() and not path.is_symlink() and sha(path.read_bytes())==MANIFEST,'R144 manifest')
    for s in path.read_text('ascii').splitlines():
        h,name=s.split('  ')
        need(Path(name).name==name and not (folder/name).is_symlink() and sha((folder/name).read_bytes())==h,'R144 bytes')
pin()
sys.path.insert(0,str(ROOT/'r144'))
import base144 as b,session144 as local
from base144 import t,p,enc,sub
r=t.run124
audit=r.audit
a=audit.a
f=r.f
old=a.a
nat=old.nat
need(all(Path(m.__file__).resolve().parent==ROOT/('r'+str(k)) for k,m in [
    (144,b),(144,local),(143,p),(139,t),(124,r),(124,audit),(107,a),(107,f),(74,old)]),'module path')
need(f.D==6 and f.FLIGHT==3 and f.N==16 and f.W==4177920 and f.OPS==70093866270720 and
     f.NS==1000000000 and f.TARGET==3352 and f.SECONDS==1800 and f.W==p.WORDS,'shared workload')
def profile(name,caps):
    need(name in p.HIGH,'candidate')
    labels=p.jobs('P/'+name)
    need(labels==[name,p.BASE,name,name] and set(caps)==set(labels),'placement')
    images=p.plan()['arms']
    for k,n in caps.items():
        g=images[k]
        need(nat(n) and n*g['nt']<=1536 and n*g['min_registers']<=65536 and n*170>=g['grid'],'residency')
    return dict(candidate=name,order=labels,blocks=caps,arms={k:images[k] for k in caps})
def policy():
    pin();b.sources()
    return dict(version=145,supervised=MANIFEST,comparison=b.PLAN,protocol=audit.load(),
        files={q:sha((HERE/q).read_bytes()) for q in ('base145.py','clock145.py','audit145.py')},
        events=26,intervals=41,host_permille=1,pad_ps=2000000,order='late',slots=6,in_flight=3,
        warmup_overlap=False,pilot=2048,pilot_strict_TOPS='2311.7824',goal=f.TARGET,seconds=1800,
        window_step_ns=1,operation_count=f.OPS,group=f.N,reservations_per_mode=1)
def load():
    blob=(HERE/'policy145.json').read_bytes()
    need(blob==enc(policy())+b'\n','policy bytes')
    return sha(blob)
if __name__=='__main__':
    need(sys.argv[1:] in (['--create'],['--verify']),'policy mode')
    if sys.argv[1]=='--create':
        with (HERE/'policy145.json').open('xb') as out:out.write(enc(policy())+b'\n')
    print('R145',load())
