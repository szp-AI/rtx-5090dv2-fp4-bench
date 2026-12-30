"""Make an independent nine-input set using the frozen reference and bit check."""
from pathlib import Path
import json,sys
from hashlib import sha256
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r60').is_dir() else HERE.parent/'release'
R60='aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708'
def need(v,s):
    if not v:raise ValueError(s)
def pin(f,h):
    need(f.is_file() and not f.is_symlink(),'expected ordinary file')
    b=f.read_bytes();need(sha256(b).hexdigest()==h,'file '+f.name)
    return b
def sealed(k,h):
    root=ROOT/k
    for ln in pin(root/'SHA256SUMS',h).decode('ascii').splitlines():
        sha,name=ln.split('  ')
        need(Path(name).name==name,'name')
        pin(root/name,sha)
sealed('r60',R60)
sys.path.insert(0,str(ROOT/'r60'))
import verify510 as v
def freeze(reference,save=False):
    path=HERE/'inputs83.json'
    if save:
        need(not path.exists(),'already prepared')
        seeds=v.plan(8)
    else:
        seeds=json.loads(path.read_bytes())['seeds']
    need(len(seeds)==9 and len(set(seeds))==9,'seeds')
    record,arrays=v.prepare(reference.resolve(strict=True),seeds)
    need(len(arrays)==9 and len({a['output_sha256'] for a in record['samples']})==9,'samples')
    raw=(json.dumps(record,sort_keys=True,separators=(',',':'))+'\n').encode('ascii')
    if save:
        with path.open('xb') as f:f.write(raw)
    need(path.read_bytes()==raw,'different inputs')
    return arrays
if __name__=='__main__':
    need(len(sys.argv)==3 and sys.argv[1] in ('--new','--verify'),'mode')
    x=freeze(Path(sys.argv[2]),sys.argv[1]=='--new')
    print(len(x),'inputs',sum(a[1].size for a in x),'outputs checked',
        sha256((HERE/'inputs83.json').read_bytes()).hexdigest())
