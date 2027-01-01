"""Independent replay of the planned warp samples. No profiler or GPU interaction."""
from pathlib import Path
from hashlib import sha256
from functools import lru_cache
import gzip,sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r140').is_dir() else HERE.parent/'release'
LOCKS={
  "65": "d6b08612aa6c132d644aeee5bf79e39423edcdbbf25276089f817708991f3fb9",
  "71": "c2a353002cd65bdf17ee9bb1fd36e8d650a11b6d969d6898de70e2fc5279ad57",
  "78": "f40becde581e3f5d80779e3d09d2435d6547373fe1988cff271bb8ad3faa5498",
  "83": "f795e42a5006b28cf834a3cce1e5a1254449790f797ef1fbde97c32623c8c14c",
  "96": "ec7440475e169fc26e99922e3ac6dd3c10fdde1961783572c754bdc65119fd11",
  "101": "cb8fbf1e0ee78cc6a218abcfdaa533d4f1072dcae44145c6829d819aab5db28e",
  "106": "eec1f5f398c7a77feb3ed2518ddc8408e5ee0a6d4892a8d066a10533bcbdb4a8",
  "113": "9e03c4baf2e0bbf501d1b747ba3abe1b1ffa247523b1028bdc424659a63d225a",
  "137": "87f5ba6fa1d23758289d90a5acde214abc1eb480adc5095e2fe52b2392cd5e6c",
  "139": "c50d7714cd727b4c3af976a8fd367f2f09a960eea2faf5e380257daec106f622",
  "140": "12eb6f5367f874fc696a266b1aa06cd80647b4876d391f5b91378faa60afd255"
}
def need(v,s):
    if not v:raise ValueError(s)
def sha(b):return sha256(b).hexdigest()
def locked(n):
    p=ROOT/('r'+str(n));f=p/'SHA256SUMS'
    need(not p.is_symlink() and not f.is_symlink() and sha(f.read_bytes())==LOCKS[str(n)],'parent lock')
    for row in f.read_text('ascii').splitlines():
        h,t=row.split('  ')
        need(Path(t).name==t and not (p/t).is_symlink() and sha((p/t).read_bytes())==h,'parent bytes')
for n in LOCKS:locked(n)
sys.path.insert(0,str(ROOT/'r140'))
import base140 as u,view140 as view
sys.path.insert(0,str(ROOT/'r139'))
import base139 as tile,plan106,plan101,plan113,design,plan71,plan78
from base140 import enc,large,split
PLANS={65:design,71:plan71,78:plan78,106:plan106,'trial':plan101,113:plan113,137:u.graph.p,96:tile.B,83:tile.C}
HISTORY=(65,71,78)
SIZE=(96,96,384,192,96,96,192,96,288)
METRICS=['sm__cycles_elapsed.sum','sm__cycles_active.sum','sm__inst_executed_pipe_tensor.sum',
         'smsp__warps_eligible.sum','smsp__warps_active.sum']
need(all(Path(m.__file__).resolve().parent==ROOT/('r'+str(101 if n=='trial' else n))
         for n,m in list(PLANS.items())+[(139,tile),(140,view)]),'plan origin')
def key(k,t):
    if k in (106,113):return PLANS[k].KEYS[t]
    if k==137:return u.ref.key(t)
    return t
@lru_cache(None)
def plan(k):
    mod=PLANS[k]
    q=mod.verify() if k==137 else mod.schema()
    groups=[]
    sizes={}
    active=[]
    for i,g in enumerate(q['order']):
        mode=g['mode']
        if mode in ('none','off'):continue
        pos=len(active)
        active.append(i)
        if mode!=('W' if k==65 else 'EATRW'):continue
        width=g['nt'] if k==83 else 0
        tags=g['tags']
        need(len(tags)==16 and q['instructions']==2139095040,'range size or work')
        groups.append([i if k in HISTORY else pos,pos,g['index'],width,tags])
        for t in tags:
            arm=key(k,t)
            if k==83:grid,nt=mod.shape(t,width)
            else:
                conf=q['arms'][mod.program(t) if k==78 else arm]
                grid,nt=conf['grid'],conf['nt']
            need(nt%32==0 and 0<nt<=1024,'warp width')
            sizes[identity(width,t)]=[identity(width,arm),grid,nt]
    need(16*len(groups)==SIZE[tuple(PLANS).index(k)],'exact range population')
    return dict(stage=k,groups=groups,slots=sizes,profiles=active if k in HISTORY else list(range(len(active))),
                records=len(q['order']) if k in HISTORY else len(active))
def identity(width,name):return (str(width)+'/' if width else '')+name
def basis():
    return dict(locks=LOCKS,metrics=METRICS,plans=[plan(k) for k in PLANS])
def check_basis():
    blob=(HERE/'basis142.json').read_bytes()
    need(blob==enc(basis())+b'\n','exact planned ranges')
    return sha(blob)
def historical(k):
    need(k in HISTORY,'capture')
    f=ROOT/('r'+str(k));name='capture'+('' if k==65 else str(k))+'.json.gz'
    h=next(s[:64] for s in (f/'SHA256SUMS').read_text('ascii').splitlines() if s[66:]==name)
    raw=(f/name).read_bytes()
    need(sha(raw)==h,'input hash')
    return json.loads(gzip.decompress(raw)),h
if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        with (HERE/'basis142.json').open('xb') as f:f.write(enc(basis())+b'\n')
    print('Fixed range plans',check_basis())
