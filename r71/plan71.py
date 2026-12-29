"""Three matched groups of sixteen launches surround each collection."""
from pathlib import Path
from hashlib import sha256
from itertools import permutations
from collections import Counter
import sys
HERE=Path(__file__).resolve().parent
BASE=HERE.parent if (HERE.parent/'r65').is_dir() else HERE.parent/'release'
def require(ok,msg):
    if not ok:raise ValueError(msg)
def pin(f,h):
    require(f.is_file() and not f.is_symlink(),'dependency')
    b=f.read_bytes()
    require(sha256(b).hexdigest()==h,'dependency '+f.name)
    return b
R65='d6b08612aa6c132d644aeee5bf79e39423edcdbbf25276089f817708991f3fb9'
for item in pin(BASE/'r65/SHA256SUMS',R65).decode('ascii').splitlines():
    h,k=item.split('  ')
    require(k==Path(k).name,'path')
    pin(BASE/'r65'/k,h)
pin(BASE/'r64/power_interval.py','194d398170336292bae73f7e7b29e56d32fc6be0e77d3cc31d678f1f00f6c7e5')
sys.path[:0]=[str(BASE/d) for d in ('r65','r61','r64')]
import design as d
from design import enc,need,digest,TAGS
need(d.base==BASE,'release')
MODES=['off','E','EAT','EATRW','EATRB','EATRI']
MAPPING=dict(zip(d.MODES,MODES,strict=True))
NAMES=dict(d.NAMES,B='smsp__warps_issue_stalled_barrier')
def columns(mode):
    need(mode in MODES,'mode')
    return [] if mode=='off' else [NAMES[k]+'.sum' for k in mode]
def sources():
    return {k:digest((HERE/k).read_bytes()) for k in ('plan71.py','run71.py','study71.py')}
def schema():
    spec=d.schema()
    need(d.OPS==70093866270720 and d.INST==2139095040,'units')
    for g in spec['order']:
        g['mode']=MAPPING[g['mode']]
    spec.update(metrics={m:columns(m) for m in MODES},r65=R65,side_order=['before','middle','after'],
                comparison='center over arithmetic mean of same-position flanks',
                endpoints=['event_ns','wall_ns'],baseline='off',rank_by='event_ns',
                eligibility='complete, all clocks and guards, event bounds and energy independent',
                samples_per_cell=4,blocks=36)
    for m in MODES:
        groups=[g for g in spec['order'] if g['mode']==m]
        need(len(groups)==6 and {g['index'] for g in groups}==set(range(3,9)),'inputs')
        orders=Counter(tuple(g['tags'][i:i+4]) for g in groups for i in range(0,16,4))
        need(orders==Counter(permutations(TAGS)),'order')
    return spec
def phase(m,side):
    return 'profiled' if side==1 and m!='off' else 'plain'
def order(spec):
    for i in range(3):
        for j,t in enumerate(TAGS):yield ('warm' if i else 'layout',i,j,t)
    for g in spec['order']:
        for side in range(3):
            for j,t in enumerate(g['tags']):yield phase(g['mode'],side),g['index'],j,t
def manifest():
    x=schema();y=list(order(x))
    need(Counter(a[0] for a in y)==dict(warm=8,layout=4,plain=1248,profiled=480),'counts')
    return dict(schema_sha256=digest(enc(x)),blocks=len(x['order']),copies=3,
        launches=len(y),words=len(y)*d.WORDS,profiled=480,tensor_observed=384,
        expected_tensor_per_launch=d.INST,continuous_verdict=None)
if __name__=='__main__':
    need(len(sys.argv)==1,'no arguments')
    print(enc(manifest()).decode())
