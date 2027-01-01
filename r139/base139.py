"""Shared launch descriptions and pinned sources for the supplementary tile comparison."""
from pathlib import Path
from hashlib import sha256
import sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r137').is_dir() else HERE.parent/'release'
FILL=(ROOT/'r138') if (ROOT/'r138').is_dir() else HERE.parent/'wide138'
LOCKS={"83":"f795e42a5006b28cf834a3cce1e5a1254449790f797ef1fbde97c32623c8c14c",
       "93":"cab53d2245529c3feae06704b76772bd6f081845ead1f8a27c0ea96a0e185c9f",
       "96":"ec7440475e169fc26e99922e3ac6dd3c10fdde1961783572c754bdc65119fd11",
       "97":"965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb",
       "124":"b06779abf0af70d2d740c26784e95e43ee9a0447d8cae617d5ee9eec4618cb80",
       "137":"87f5ba6fa1d23758289d90a5acde214abc1eb480adc5095e2fe52b2392cd5e6c"}
FILL_SHA='aa7a0df94fffa84103ff4399fe9e5aeabec63bdbaa8304cb5c298e33779523af'
def need(v,t):
    if not v:raise ValueError(t)
def sha(b):return sha256(b).hexdigest()
def pins():
    need(sha((FILL/'fill138.py').read_bytes())==FILL_SHA,'host prefill')
    for n,h in LOCKS.items():
        folder=ROOT/('r'+n)
        raw=(folder/'SHA256SUMS').read_bytes()
        need(sha(raw)==h,'pinned sources')
        for v in raw.decode('ascii').splitlines():
            m,f=v.split('  ')
            need(Path(f).name==f and not (folder/f).is_symlink() and sha((folder/f).read_bytes())==m,'earlier component')
pins()
sys.path[:0]=[str(ROOT/'r137'),str(FILL)]
import base137 as prior,ms137,fill138 as fast
sys.path[:0]=[str(ROOT/('r'+str(t))) for t in (97,96,83,93,124)]
import run97 as numeric,run96 as draw,run83 as screen,run93 as known,link93,link83,device as u,run124
from base137 import a,b,enc,large,clients,paired78
A=numeric.plan;B=draw.p;C=screen.p;D=known.x
TAGS=(97,96,83,'matched','drawn')
need(all(Path(m.__file__).resolve().parent==ROOT/('r'+str(n)) for n,m in [
    (97,numeric),(96,draw),(83,screen),(93,known),(124,run124),(137,prior)]) and
    Path(fast.__file__).resolve()==FILL/'fill138.py' and known.run is screen and numeric.p is B and D.a is C and
    u.PAD==fast.PAD and u.STRIDE==fast.STRIDE,'module identity')
def plans():
    a,b,c,d=A.schema(),B.schema(),C.schema(),D.protocol()
    need(len(a['identity'])==15 and len(a['configurations'])==27 and len(a['digests'])==16,'numerical plan')
    for s in (b,c):
        need(set(s['arms'])<=set(a['identity']) and all(v['image']==a['identity'][t][3] for t,v in s['arms'].items()),'shared binaries')
    need(len(list(A.order(a)))==864 and len(list(B.order([0]*2016)))==2520 and
         len(list(C.schedule(c)))==1512 and d['total_per_stage']==2664,'lengths')
    return {97:a,96:b,83:c,'matched':d,'drawn':d}
def locks(k,arm=None,width=None):
    need(k in (96,'drawn'),'assignment series')
    if k==96:return HERE.parent/'measurement96/used96.lock'
    need(arm in screen.TAGS and width in known.WIDTHS,'nominee')
    return HERE.parent/'confirm93'/('used93-'+arm+'-'+str(width)+'.lock')
