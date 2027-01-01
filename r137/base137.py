"""Frozen dependencies and unsplittable source identities for the graph comparison."""
from pathlib import Path
from hashlib import sha256
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r136').is_dir() else HERE.parent/'release'
LOCKS={'134':'a1dadd09fc6b9325080cbb1798a5b07d428053fb208ff1af476e1174caf74fcf','136':'359401854eae0d06a7a5a1716ffd899d2716e2136457e440b05b05beb6aff7b0'}
def sha(v):return sha256(v).hexdigest()
def need(q,e):
    if not q:raise ValueError(e)
def pins():
    for n,seal in LOCKS.items():
        folder=ROOT/('r'+n);m=folder/'SHA256SUMS'
        need(not folder.is_symlink() and not m.is_symlink() and sha(m.read_bytes())==seal,'source lock')
        for line in m.read_text('ascii').splitlines():
            h,t=line.split('  ')
            need(Path(t).name==t and not (folder/t).is_symlink() and sha((folder/t).read_bytes())==h,'source file')
pins()
sys.path[:0]=[str(ROOT/('r'+k)) for k in LOCKS]
import export134 as verified,plan136 as graph,ms137
from graph136 import Graph
from parents131 import a,b,large,split,enc
import effects106 as fit, study106 as old, paired78,clients
classic=graph.p
rx=large.core.Receiver
io=sys.modules[rx.__module__]
need(verified.ev.prior.window.HERE==ROOT/'r131' and graph.ROOT==ROOT and a is graph.a and a.s.p is classic and
     old is a.s.study106 and old.scores is fit and io is b.receiver,'parent consistency')
FILES=('ms137.py','base137.py','plan137.py','judge137.py','review137.py','measure137.py','session137.py')
def sources():
    pins()
    verified.sources()
    graph.verify()
    return {n:sha((HERE/n).read_bytes()) for n in FILES}
def key(k):return classic.KEYS[graph.tag(k)]
def evidence(base,alternate,binding):
    data,summary,_=verified.local(base,alternate,binding)
    need(summary['order']==[105,116,106,'basis','partial','trial',113] and summary['selected_stage'] is None and
         summary['continuous_result'] is None,'completed earlier screens without promotion')
    need(ms137.screen(data)==[[106,1854],['trial',2232],[113,1080]],'physical event representation')
    caps=large.r.unpack(large.r.files(base,[105])[105][0])['device_capacity']
    return dict(review=sha(enc(data)),stages=[v['pair'] for v in data['records']],capacity=caps)
