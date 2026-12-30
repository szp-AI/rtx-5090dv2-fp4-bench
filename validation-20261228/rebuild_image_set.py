"""Rebuild one representative of each R82 whole-image digest.
Host-only, no driver context. Uses the original compiler and cuobjdump.
The optional local directory holds compiler output and never needs to be published.
"""
from pathlib import Path
from hashlib import sha256
import argparse,json,subprocess,sys,os
INDEX='9811f531c3bcf55bcc598275cff0cb149de147f17198dfa851412577a1677c3f'
def need(q,msg):
    if not q:raise ValueError(msg)
def digest(raw):return sha256(raw).hexdigest()
def bind(folder):
    index=(folder/'SHA256SUMS').read_bytes()
    need(digest(index)==INDEX,'unexpected R82')
    for line in index.decode('ascii').splitlines():
        h,k=line.split('  ');f=folder/k
        need(Path(k).name==k and f.is_file() and not f.is_symlink() and digest(f.read_bytes())==h,'source')
    sys.path.insert(0,str(folder))
    import search82 as s
    need(s.HERE.resolve()==folder,'module identity')
    return s

def run(release,tools,scratch):
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'Windows host isolation')
    release=release.resolve(strict=True);tools=tools.resolve(strict=True)
    s=bind(release)
    raw=s.read(release/'paths82.json.gz')
    orders=s.space()
    unique={}
    need(len(orders)==len(raw)==1680,'order count')
    for j,row in enumerate(raw):
        s.validate(j,row,orders)
        unique.setdefault(row[0]['cubin_sha256'],j)
    chosen=list(unique.values())
    need(len(chosen)==321,'image count')
    need(not scratch.is_symlink(),'local output')
    scratch.mkdir(parents=True,exist_ok=True)
    scratch=scratch.resolve()
    need(not any(f==scratch or f in scratch.parents for f in (tools,release)),'separate folder')
    s.b.screen60.setup(tools)
    created=0
    for start in range(0,len(chosen),12):
        group=chosen[start:start+12]
        def verified(i):
            f=scratch/(str(i)+'.cubin')
            if not f.exists():return False
            need(f.is_file() and not f.is_symlink() and digest(f.read_bytes())==raw[i][0]['cubin_sha256'],'cached image digest')
            return True
        fresh=[i for i in group if not verified(i)]
        if fresh:
            records,blobs=s.build(tools,[orders[i] for i in fresh])
            for j,record,data in zip(fresh,records,blobs,strict=True):
                need(raw[j]==record and digest(data)==raw[j][0]['cubin_sha256'],'exact route')
                with (scratch/(str(j)+'.cubin')).open('xb') as f:f.write(data)
                created+=1
        for i in group:
            src=scratch/(str(i)+'.cubin');out=scratch/(str(i)+'.txt')
            need(verified(i) and not out.is_symlink(),'local pair')
            def listing():
                return subprocess.check_output([str(tools/'cuobjdump.exe'),'--dump-sass',str(src)],timeout=45)
            if not out.exists():
                text=listing()
                with out.open('xb') as f:f.write(text)
            text=out.read_bytes().decode('ascii')
            record,inst=s.b.decode(text)
            need(all(raw[i][0][k]==v for k,v in record.items()) and s.t.trace(raw[i][0],inst)==raw[i][1],'disassembly')
        if not start%60 or start+len(group)==len(chosen):
            print('Host replay',start+len(group),'of',len(chosen),'new images',created,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('release','tools','scratch'):p.add_argument(name,type=Path)
    args=p.parse_args();run(args.release,args.tools,args.scratch)
