"""Offline review of every condition and both time brackets."""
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
def main():
    seal()
    import audit75 as a,archive75 as pack
    blob=pack.unpack(json.loads((folder/'catalog75.json').read_bytes()))
    result,rows=a.check(blob)
    check((folder/'analysis75.json').read_bytes()==a.encoded(result)+b'\n','replay')
    check(len(rows)==250 and result['launches']==900 and result['words']==10027008000,'totals')
    print('R75',result['launches'],'launches',result['words'],'words',result['timing_eligible'])
if __name__=='__main__':main()
