"""Complete short-screen clocks. Export only after R131 admission. R132 is a partial review only."""
from pathlib import Path
import sys,json,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base134 import need,sha,enc,large,split,prior,sources
import events134 as ev
def local(base,other,binding):
    before=sources()
    old,report=prior.local(base,other,binding)
    entries=[]
    for v in old['records']:
        k=v['stage']
        review,folder=(large.r,base) if type(k) is int else (split.r,other)
        files=review.paths(folder,k)[:2]
        need(all(not f.is_symlink() for f in files),'literal records')
        pair=[f.read_bytes() for f in files]
        need([sha(raw) for raw in pair]==v['pair'],'reviewed stage changed')
        entries.append(ev.expand(v,review.unpack(pair[0])))
    data=ev.pack(entries)
    new,reduced=ev.read(data)
    need(enc(old)==enc(reduced) and enc({k:v for k,v in new.items() if k!='clock_checks'})==enc(report)
         and before==sources(),'original data, scores and source')
    return data,new,reduced
def read_file(path):
    raw=path.read_bytes()
    data=json.loads(raw)
    need(raw==enc(data)+b'\n','canonical bytes')
    return data
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    z=ap.add_mutually_exclusive_group(required=True)
    z.add_argument('--local',type=Path,nargs=2,metavar=('STANDARD','SPLIT'))
    z.add_argument('--read',type=Path)
    z.add_argument('--legacy',type=Path)
    ap.add_argument('--binding',type=Path)
    ap.add_argument('--save',type=Path)
    mode=ap.add_mutually_exclusive_group()
    mode.add_argument('--json',action='store_true')
    mode.add_argument('--panels',action='store_true')
    x=ap.parse_args()
    if x.local:
        need(x.binding and x.save and not x.save.is_symlink(),'local binding and new file')
        data,report,reduced=local(*x.local,x.binding)
        large.write(x.save,enc(data)+b'\n')
        need(enc(ev.read(read_file(x.save)))==enc((report,reduced)),'saved comparison')
    else:
        need(not x.binding and not x.save,'offline only')
        if x.legacy:
            need(not x.panels,'partial view')
            print(enc(ev.legacy(read_file(x.legacy))).decode())
            return
        report,reduced=ev.read(read_file(x.read))
    if x.panels:print(enc(prior.panel_rows(reduced,report)).decode())
    elif x.json:print(enc(report).decode())
    else:
        for row in report['clock_checks']:
            print('Clock rows',row['stage'],row['checked'],'excess',row['total'],'draws',row['draws'])
        prior.display(report)
if __name__=='__main__':cli()
