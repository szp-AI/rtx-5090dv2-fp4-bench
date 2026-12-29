"""Replay only a sealed evidence set. No driver or measurement APIs are used."""
from pathlib import Path
from hashlib import sha256
import json,gzip,sys
folder=Path(__file__).resolve().parent
sys.path.insert(0,str(folder))
def check(x,m):
    if not x:raise ValueError(m)
def seal():
    files=set()
    for line in (folder/'SHA256SUMS').read_text('ascii').splitlines():
        desired,name=line.split('  ')
        f=folder/name
        check(name==Path(name).name and name not in files and f.is_file() and not f.is_symlink(),'name')
        check(sha256(f.read_bytes()).hexdigest()==desired,'file digest '+name)
        files.add(name)
    check(files=={p.name for p in folder.iterdir() if p.is_file()}-{'SHA256SUMS'},'coverage')
def review():
    seal()
    import review73 as r,plan73 as s
    doc=r.evaluate([(folder/(key+'73.json.gz')).read_bytes() for key in s.SETS])
    check(s.encode(doc)==(folder/'analysis73.json').read_bytes().strip(),'reconstruction')
    d=doc['summary']
    check(d['timing_ok'] and d['duration'] is None and d['words']==4224*s.W and d['scored']==4096,'scope')
    print('R73',d['words'],d['control_ok'],d['chosen'])
if __name__=='__main__':review()
