"""Repeat only the interrupted pair, using the same complete two-arm protocol."""
import sys,json,gzip,time,hashlib
from pathlib import Path
from contextlib import ExitStack
work=Path(__file__).resolve().parent
sys.path.insert(0,str(work))
if hashlib.sha256((work/'paired_local.py').read_bytes()).hexdigest()!='561771cf1210521feb23e6bbd94883de2b6fc2369c5b442eab59ad22476871e1':
    raise RuntimeError('controller changed')
import paired_local as p
def main(folder,dest,run):
    read=lambda k:json.loads(gzip.decompress((folder/(k+'.json.gz')).read_bytes()))
    meta=read('observer-all')
    fail=read('sparse-confirm-failed')
    p.check(not meta['complete'] and meta['seen_self'] and meta['script']==p.ME and
            fail['reason']=='invalid engine row' and fail['stage']=='confirm' and
            fail['kind']=='sparse' and fail['completed']==1,'failure metadata')
    p.api.checks()
    winner=None
    for step in ['validate','screen','steady']:
        d=read('sparse-'+step)
        p.check(d['kind']=='sparse' and d['stage']==step and d['selected']==winner and d['complete']
                and d['controller']==p.ME and p.api.analyze(d)==d['summary'],'prior evidence')
        if step=='screen': winner=d['summary']['candidate']
    p.check(fail['progress']=={'seed':p.SEEDS[4],'name':winner,'part':'checked_batches'},'interruption')
    if not run: return print('CPU preflight OK',winner)
    dest.mkdir(exist_ok=False)
    print('READY',winner,p.now(),flush=True)
    deadline=time.monotonic()+240
    while p.quiet.competing():
        p.check(time.monotonic()<deadline,'busy')
        time.sleep(.4)
    with ExitStack() as es:
        watch=p.Live(es)
        start=time.monotonic()
        success=False
        try:
            watch.ready()
            p.check(watch.card==d['device'],'same GPU setup')
            p.test_one(dest,watch,'sparse','confirm',winner)
            success=True
        finally:
            p.record(dest/'observer-repeat.json.gz',dict(complete=success,elapsed_s=time.monotonic()-start,
                     samples=watch.all,seen_self=watch.seen_self,script=p.ME,end=p.now(),
                     caller=p.sha(Path(__file__).read_bytes())))
            print('GPU RELEASED',p.now(),flush=True)
if __name__=='__main__':
    p.check(len(sys.argv)==1 or len(sys.argv)==3 and sys.argv[1]=='--device','--device <fresh directory>')
    main(work/'batch01',work/sys.argv[-1],len(sys.argv)>1)
