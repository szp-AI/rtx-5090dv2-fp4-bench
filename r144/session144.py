"""Supervised two-stream check. No application control or power changes."""
from pathlib import Path
from time import perf_counter_ns as now
import sys,os,argparse,ctypes as ct
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base144 import HERE,ROOT,need,sha,enc,t,p,sub,prep,BOARD,LARGE,PLAN,NAMES,sources,prerequisite
import review144,load144
def prepare(x):
    before=now();plans=t.plans()
    images,witness,quiet,eng=t.numeric.prepare(x.compiler.resolve(strict=True),plans[97])
    need(len(witness)==16 and len(images)==15,'witness plan')
    del witness
    chosen={n:images[n] for n in NAMES}
    need(all(sha(v)==p.plan()['arms'][n]['image'] for n,v in chosen.items()),'program images')
    rows=prep.build(96,x.reference.resolve(strict=True),plans)
    masks=prep.verify(plans,96,rows)
    need(len(masks)==len(rows)==9 and t.u.STRIDE==sub.STRIDE,'references')
    print('CPU prepared',len(chosen),'images, nine references',round((now()-before)/1e9,3),flush=True)
    return dict(images=chosen,quiet=quiet,eng=eng,refs=rows,masks=masks)
def new(path):
    need(not path.exists() and not path.is_symlink() and path.parent.is_dir(),'new location')
def paths(folder):
    return folder/'dual144.json.gz',folder/'dual144.private',folder/'summary144.json'
def inspect_local(folder,binding,witness):
    need(folder.is_dir() and not folder.is_symlink(),'measurement folder')
    primary,seal,_=paths(folder)
    need(all(f.is_file() and not f.is_symlink() for f in (primary,seal)),'local pair')
    scope=t.a.bind117.Scope(binding)
    blob=primary.read_bytes()
    BOARD.verify(scope,seal,'R144',[blob])
    decision=review144.review(LARGE.r.unpack(blob),witness)
    need(primary.read_bytes()==blob,'record changed')
    scope.final()
    return dict(decision,raw=sha(blob))
def perform(x,data,witness,source,marker):
    folder=x.device;new(folder);new(marker)
    folder.mkdir()
    raw,seal,summary=paths(folder)
    def reserve():
        new(marker)
        LARGE.write(marker,enc(dict(plan=PLAN,study=144,holdout=True))+b'\n')
    doc=dict(version=144,plan=PLAN,source=source,witness=witness,complete=False,rows=[],draws=[])
    try:
        print('START R144',flush=True)
        current=load144.acquire(doc,data,x.binding,reserve)
        doc['complete']=True
        expected=review144.review(doc,witness)
        blob=LARGE.pack(doc)
        LARGE.write(raw,blob)
        BOARD.link(current,seal,'R144',[blob])
        need(prerequisite(x.prior,x.binding)==witness and source==sources(),'parents changed')
        checked=inspect_local(folder,x.binding,witness)
        need(enc(checked)==enc(dict(expected,raw=sha(blob))),'saved replay')
        LARGE.write(summary,enc(checked)+b'\n')
        print('DONE',doc['decision'],checked['words'],checked['health']['valid'],
              checked['score']['eligible'],'No duration result',flush=True)
    except BaseException as exc:
        doc.update(complete=False,reason=type(exc).__name__)
        LARGE.write(folder/'incomplete144.json.gz',LARGE.pack(doc))
        print('INCOMPLETE',len(doc['rows']),type(exc).__name__,flush=True)
        raise
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    g=ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--prepare',action='store_true')
    g.add_argument('--device',type=Path)
    g.add_argument('--review',type=Path)
    for k in ('compiler','reference','binding','prior'):ap.add_argument('--'+k,type=Path)
    x=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and ct.sizeof(ct.c_void_p)==8,'isolated Windows x64')
    code=sources()
    if not x.prepare:need(x.binding and x.prior,'original R139 folder and local binding')
    if x.review:
        need(not x.compiler and not x.reference,'review only')
        s=inspect_local(x.review,x.binding,prerequisite(x.prior,x.binding))
        file=paths(x.review)[2]
        need(not file.is_symlink() and file.read_bytes()==enc(s)+b'\n','stored summary')
        print(enc(s).decode())
        return
    need(x.compiler and x.reference,'preparation inputs')
    marker=ROOT.parent/'pair144'/'used144.lock'
    if x.device:
        need(sys.stdin.isatty(),'foreground terminal')
        new(x.device);new(marker)
    else:need(not x.binding and not x.prior,'host only')
    data=prepare(x)
    need(code==sources(),'source drift')
    if x.prepare:return
    witness=prerequisite(x.prior,x.binding)
    print('READY. Require a supervised, idle GPU. Type GO to start. Anything else exits.',flush=True)
    if input()!='GO':return
    need(code==sources() and witness==prerequisite(x.prior,x.binding),'prior records changed')
    perform(x,data,witness,code,marker)
if __name__=='__main__':cli()
