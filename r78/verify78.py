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
    import plan78 as p,study78
    report=study78.audit((folder/'capture78.json.gz').read_bytes())
    check(p.enc(report)==(folder/'analysis78.json').read_bytes().strip(),'round trip')
    m=p.manifest()
    check(report['timing_usable'] and report['electrical']['consistent'] is True and
          report['event_excess']==0,'time coverage')
    check(report['words']==m['total_words'] and report['range_count']==report['exact_tensor_ranges']==m['profiles']
          and report['exact_tensor_count']==m['expected_tensor'] and report['continuous_verdict'] is None,'scope')
    check(report['capacity_blocks']==p.LIMITS and report['capacities_warps']==dict(q0=12,free=48,level=48,half=24),
          'predicted capacities')
    print('R78',m['launches'],m['total_words'],m['profiles'],report['results']['candidates'])
if __name__=='__main__':review()
