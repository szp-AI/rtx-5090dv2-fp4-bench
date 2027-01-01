"""Extend the complete original local admission. Releases use no private paths or board bindings."""
from pathlib import Path
import argparse,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import core142 as c
from basis142 import HERE,ROOT,need,enc,large,split,view,sha,check_basis
def links(prev):
    f=prev['family'];d=prev['legacy']
    if f==137:return {137:d['source']}
    if f==134:return {r['stage']:r['pair'][0] for r in d['records'] if r['stage'] in (106,'trial',113)}
    need(f==139,'family')
    return {k:h for k,h,_,_ in d if k in (96,83)}
def project(prev,docs):
    attached=links(prev)
    need(attached and list(docs)==list(attached),'complete profiles')
    records=[]
    for k,d in docs.items():
        r=c.extract(k,d,attached[k])
        c.verify(r)
        obs,=[m['observation'] for m in prev['meters'] if m['observation']['stage']==k]
        need(r['events']==[x[4] for x in obs['rows'][-len(r['events']):]],'profile clock alignment')
        if k==137:
            earlier=prev['legacy']
            need(r['counts']==[row for group in earlier['counts'] for row in group] and
                 {t:a['totals'] for t,a in r['summary'].items()}==earlier['computed']['totals'],'graph counter alignment')
        records.append(r)
    return dict(version=142,basis=check_basis(),prior=prev,records=records,duration=None)
def source():
    return [sha((HERE/name).read_bytes()) for name in ('view142.py','core142.py','basis142.py','check142.cjs','basis142.json')]
def local(x):
    prev={134:view.local_screens,137:view.local_graph,139:view.local_tile}[x.family](x)
    need(prev['origin']=='local review' and prev['source']==view.source(),'original local review')
    docs={}
    for v in prev['meters']:
        setup=prev['legacy']['setup'] if x.family==137 else None
        need(enc(v['summary'])==enc(view.m.summarize(v['observation'],setup)),'offline meter replay')
    for k,h in links(prev).items():
        obj=large.r
        if k==137:path=x.local/'screen137.json.gz'
        elif k in (96,83):
            import review139
            need(Path(review139.__file__).resolve().parent==ROOT/'r139','tile origin')
            path=review139.paths(x.local,k)[0]
        else:
            if k=='trial':obj=split.r
            path=obj.paths(x.prior[int(k=='trial')],k)[0]
        raw=path.read_bytes()
        need(not path.is_symlink() and sha(raw)==h,'source commitment')
        docs[k]=obj.unpack(raw)
    return project(prev,docs)
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('family',type=int,choices=(134,137,139))
    ap.add_argument('--prior',type=Path,nargs=2)
    ap.add_argument('--local',type=Path)
    ap.add_argument('--binding',type=Path,required=True)
    ap.add_argument('--save',type=Path,required=True)
    ap.add_argument('--save140',type=Path)
    ap.add_argument('--save134',type=Path)
    x=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and bool(x.local)==(x.family!=134) and
         bool(x.prior)==(x.family!=139),'acquisition inputs')
    need(not x.save134 or x.family==134,'screen review only')
    paths=[p for p in (x.save,x.save140,x.save134) if p]
    need(len(set(p.resolve() for p in paths))==len(paths) and all(
        not p.is_symlink() and not p.exists() and p.parent.is_dir() for p in paths),'new outputs')
    before=source()
    out=local(x)
    need(before==source(),'unchanged programs')
    for p,val in ((x.save,out),(x.save140,out['prior']),(x.save134,out['prior']['legacy'])):
        if p is None:continue
        raw=enc(val)+b'\n'
        large.write(p,raw)
        need(p.read_bytes()==raw,'export bytes')
    print('Per-range capacity checks',[(r['stage'],len(r['counts'])) for r in out['records']],'No duration result')
if __name__=='__main__':cli()
