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
    import plan71 as p,study71
    report=study71.audit((folder/'capture71.json.gz').read_bytes())
    check(p.enc(report)==(folder/'analysis71.json').read_bytes().strip(),'round trip')
    n=p.manifest()
    check(report['timing_usable'] and report['electrical']['consistent'] is True and report['event_excess']==0,'time coverage')
    check(report['words']==n['words'] and report['range_count']==n['profiled'] and
        report['exact_tensor_ranges']==n['tensor_observed'] and report['continuous_verdict'] is None,'scope')
    check(report['results']['common_T']['cells']==96 and report['results']['profiled']['cells']==120 and
        report['results']['plain']['cells']==312,'strata')
    print('R71',report['words'],report['exact_tensor_count'],n['schema_sha256'])
if __name__=='__main__':review()
