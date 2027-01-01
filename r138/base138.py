"""Offline inputs and source checks. No CUDA driver loading."""
from pathlib import Path
from hashlib import sha256
import sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r130').is_dir() else HERE.parent/'release'
LOCKS={"118":"2e7bcedf8515e1a8df5697f40c7c74e2a35520b9047dbbaf2b4e85130838cccc","130":"9102624a8d6ac0ca1abc328cdd7e0504ebf42f5b51bea2c2f35776430199ef52"}
def need(v,m):
    if not v:raise ValueError(m)
def sha(b):return sha256(b).hexdigest()
def sources():
    result={}
    for n,h in LOCKS.items():
        d=ROOT/('r'+n)
        raw=(d/'SHA256SUMS').read_bytes()
        need(sha(raw)==h,'source manifest')
        for line in raw.decode('ascii').splitlines():
            code,f=line.split('  ')
            need(Path(f).name==f and not (d/f).is_symlink() and sha((d/f).read_bytes())==code,'input source')
        result[n]=h
    result.update({n:sha((HERE/n).read_bytes()) for n in ('base138.py','fill138.py','time138.py','study138.py')})
    return result
def enc(d):return json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def parents():
    sources()
    sys.path[:0]=[str(ROOT/t) for t in ('r130','r118')]
    import memory130 as model
    from parents130 import receiver,schedule
    need(Path(receiver.__file__).resolve()==ROOT/'r118/receiver118.py' and
         Path(model.__file__).resolve()==ROOT/'r130/memory130.py' and
         model.p is schedule,'corresponding components')
    return model,receiver
