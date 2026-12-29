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
    import shape72 as s,review72
    doc=review72.evaluate((folder/'capture72.json.gz').read_bytes())
    check(s.enc(doc)==(folder/'analysis72.json').read_bytes().strip(),'reconstruction')
    check(doc['words']==630*4177920 and doc['launches']==630 and doc['duration'] is None,'scope')
    check(not doc['timing_eligible'] and doc['event_excess']==0 and doc['energy']['consistent'] is False and
        doc['promoted']==[],'failed meter replay')
    import repeat72
    series=repeat72.evaluate((folder/'series72.json.gz').read_bytes())
    check(s.enc(series)==(folder/'pooled72.json').read_bytes().strip(),'extended capture')
    check(series['words']==1890*4177920 and len(series['copies'])==3 and series['duration'] is None,'repeat scope')
    check(series['timing_eligible'] or not series['promoted'],'selection')
    print('R72 repeat',series['words'],series['timing_eligible'],series['promoted'])
    check(len(doc['timers'])==6 and len(doc['scores'])==14,'programs')
    print('R72',doc['words'],doc['sha256'],doc['promoted'])
if __name__=='__main__':review()
