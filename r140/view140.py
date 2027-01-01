"""Supervised review. Plain-text exports only contain anonymous diagnostics and relative times."""
from pathlib import Path
import sys,argparse,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base140 import HERE,ROOT,enc,sha,need,source,large,split,graph,verified,ms137,review137
import meter140 as m
def package(family,kind,prior,sets):
    return dict(version=140,source=source(),family=family,origin=kind,legacy=prior,meters=sets,duration=None)
def graph_data(doc,old,kind):
    need(old['kind']==kind,'review type')
    data=m.export(137,doc)
    s=data['summary']
    need(s['gap_ns']==old['observed']['gap_ns'] and s['usable']==old['computed']['timing_usable'] and
        all(s['electrical'][k] is old['observed'][k] for k in ('consistent','enough_coverage')),'graph agreement')
    return package(137,kind,old,[data])
def synthetic(i=1):
    from fixture137 import fixture
    d=fixture(i)
    r=review137.audit(d)
    return graph_data(d,graph.project(d,r,'synthetic',None),'synthetic')
def local_graph(x):
    p=x.local/'screen137.json.gz'
    d=graph.local(x)
    raw=p.read_bytes()
    need(sha(raw)==d['source'] and not p.is_symlink(),'prior source')
    return graph_data(large.r.unpack(raw),d,'local review')
def screens_data(d,docs,kind):
    pairs=[v for v in d['records'] if v['stage'] in (106,'trial',113)]
    expected=ms137.screen(d)
    need(expected==[[v['stage'],v['rows']] for v in pairs] and list(docs)==[v['stage'] for v in pairs],'prior stage order')
    out=[]
    for v in pairs:
        k=v['stage']
        record=m.export(k,docs[k]);s=record['summary']
        need((s['gap_ns'],s['polls'],s['event_excess'],s['usable'],record['observation']['end'])==
             (v['gap_ns'],v['polls'],v['event_excess'],v['usable'],v['observed_end_ns']),'stage agreement')
        out.append(record)
    return package(134,kind,d,out)
def local_screens(x):
    base,other=x.prior
    d,r,_=verified.local(base,other,x.binding)
    docs={}
    for v in d['records']:
        k=v['stage']
        if k not in (106,'trial',113):continue
        obj,folder=(split.r,other) if k=='trial' else (large.r,base)
        path=obj.paths(folder,k)[0]
        val=path.read_bytes()
        need(not path.is_symlink() and sha(val)==v['pair'][0],'source changed')
        docs[k]=obj.unpack(val)
    return screens_data(d,docs,'local review')
def local_tile(x):
    sys.path.insert(0,str(ROOT/'r139'))
    import review139 as rev
    need(Path(rev.__file__).resolve().parent==ROOT/'r139','sealed tile review')
    # The verified metadata is kept local. Only commitments are sent to the public timing audit.
    proof=rev.verify(x.local,x.binding)
    meters=[];links=[]
    for k,h,h2,words,_ in proof['records']:
        if k==97:continue
        path=rev.paths(x.local,k)[0]
        data=path.read_bytes()
        need(not path.is_symlink() and sha(data)==h,'changed tile record')
        obj=m.export(k,large.r.unpack(data))
        need(obj['summary']['usable'] is True,'timing admission')
        meters.append(obj)
        links.append([k,h,h2,words])
    return package(139,'local review',links,meters)
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('family',type=int,choices=(134,137,139))
    ap.add_argument('--local',type=Path)
    ap.add_argument('--prior',nargs=2,type=Path)
    ap.add_argument('--binding',type=Path,required=True)
    ap.add_argument('--save',type=Path,required=True)
    x=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and bool(x.local)==(x.family!=134) and
         bool(x.prior)==(x.family!=139),'original acquisition folders')
    need(not x.save.is_symlink() and not x.save.exists() and x.save.parent.is_dir(),'new output')
    key=source()
    result={134:local_screens,137:local_graph,139:local_tile}[x.family](x)
    need(key==result['source']==source(),'unchanged program')
    for v in result['meters']:
        setup=result['legacy']['setup'] if x.family==137 else None
        need(enc(v['summary'])==enc(m.summarize(v['observation'],setup)),'offline replay')
    large.write(x.save,enc(result)+b'\n')
    print('Checked',x.family,[(v['observation']['stage'],v['summary']['gap_ns']) for v in result['meters']],
          'No continuous result')
if __name__=='__main__':cli()
