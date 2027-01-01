"""Only pinned validation and candidate sources. No measurements on import."""
from pathlib import Path
import sys,hashlib,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r125').is_dir() else HERE.parent/'release'
LOCKS={"97":"965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb","99":"7a969b63b3db559c70d26f89869083936f375727c93743613ab05a537c5cae85","101":"cb8fbf1e0ee78cc6a218abcfdaa533d4f1072dcae44145c6829d819aab5db28e","117":"ae72420fac6bd2a277e9f3b2aa0056f56b76d31978c3e7fc1e51e8897a81ff63","118":"2e7bcedf8515e1a8df5697f40c7c74e2a35520b9047dbbaf2b4e85130838cccc","122":"752f17403b38315e7a41d8c695c62dbddd373d5d0e844f0299bcc299f812dd64","125":"d9ecebc45b9cddc0a378317de2d6b02f26ce82b629b574945cf2b226424ea25b"}
def need(s,msg):
    if not s:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def check():
    for k,h in LOCKS.items():
        d=ROOT/('r'+k);z=d/'SHA256SUMS'
        need(not d.is_symlink() and not z.is_symlink() and sha(z.read_bytes())==h,'manifest')
        for line in z.read_text('ascii').splitlines():
            u,name=line.split('  ')
            x=d/name
            need(Path(name).name==name and not x.is_symlink() and sha(x.read_bytes())==u,'source')
check()
def location():
    d=HERE.parent/'parts101'
    if not d.is_dir():return ROOT/'r101'
    need(not d.is_symlink(),'source folder')
    for s in (ROOT/'r101/SHA256SUMS').read_text('ascii').splitlines():
        z,k=s.split('  ')
        if not (k.endswith('.py') or k.endswith('.json')):continue
        f=d/k
        need(not f.is_symlink() and sha(f.read_bytes())==z,'private copy')
    need({f.name for f in d.glob('*.py')}=={f.name for f in (ROOT/'r101').glob('*.py')},'source list')
    return d
CASES=location()
sys.path[:0]=[str(CASES)]+[str(ROOT/('r'+k)) for k in ('125','122','118')]
import proof101 as base,plan101 as schedule,verify101 as proof_check,run101 as runner,study101 as study
import pack125 as packed,range122 as paired
import receiver118 as receiver
need(base.ROOT==ROOT and schedule.HERE==CASES and runner.p is schedule and runner.proof101 is base and packed.HERE==ROOT/'r125' and
    paired.HERE==ROOT/'r122','roots')
