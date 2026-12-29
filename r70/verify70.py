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
    import scheme70 as s,inspect70
    blob=(folder/'capture70.json.gz').read_bytes()
    raw=gzip.decompress(blob);d=json.loads(raw)
    check(s.encode(d)==raw and d['kind']=='device','capture type')
    result=inspect70.assess(d)
    result['source']=s.hexof(blob)
    check(s.encode(result)==(folder/'analysis70.json').read_bytes().strip(),'analysis')
    check(result['duration_result'] is None and result['validated_words']==1600*s.W and
        result['shots']==1600 and result['stats']['complete_segments']==32,'trial')
    check(result['power_pass'] and result['monitor']['energy']['consistent'] is True,'power coverage')
    print('R70',result['shots'],result['validated_words'],result['follow_up'])
if __name__=='__main__':review()
