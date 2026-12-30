"""One preselected held-out FP4 test. Host preparation is explicitly separate."""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
import argparse,sys,os,ctypes as c,gzip,secrets
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan93 as x,grade93
from plan93 import need,enc,digest,study,run,TAGS,WIDTHS,STAGES,z
p=x.a
d=p.d
paired78=study.paired78
def heldout(w,doc,arm,width,stage):
    for row in x.warm():run.launch(w,doc,*row)
    if stage=='matched':
        for j,row in enumerate(list(x.scheduled(stage,arm,width,[]))[72:]):
            run.launch(w,doc,*row)
            if j%432==431:print('FULL INPUT',j//432+1,len(doc['rows']),flush=True)
    else:
        need(stage=='drawn','stage')
        origin=w.watch.t0
        lock=x.HERE/('used93-'+arm+'-'+str(width)+'.lock')
        for j,(idx,nt,slot,pair,prefix) in enumerate(z.blocks(arm,width)):
            for offset,t in enumerate(prefix):
                run.launch(w,doc,stage,idx,nt,slot+offset,t)
            need(len(doc['rows'])==72+j*9+8,'prefix count')
            if j==0:
                # Keep a permanent, non-identifying marker even if a later draw fails.
                with lock.open('xb') as f:
                    f.write(enc([doc['screen'],doc['previous'],arm,width]));f.flush();os.fsync(f.fileno())
            before=tick()-origin
            flag=secrets.randbits(1)
            after=tick()-origin
            doc['draws'].append([before,flag,after])
            run.launch(w,doc,stage,idx,nt,slot+8,pair[flag])
            if j%48==47:print('FULL INPUT',j//48+1,len(doc['rows']),flush=True)
def collect(stack,watch,doc,recipe,images,inputs):
    import device
    w=device.Work(stack,watch,doc,recipe['arms'],images,inputs)
    caps={}
    for width in WIDTHS:
        values={}
        for name in TAGS:
            _,nt=p.shape(name,width)
            val=device.I()
            w.cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',c.byref(val),w.fs[name],nt,device.U(0))
            values[name]=val.value
        caps[str(width)]=values
    doc['capacity']=caps
    study.check_caps(doc,recipe)
    print('CAPACITY',caps,flush=True)
    heldout(w,doc,doc['arm'],doc['width'],doc['stage'])
    count=0
    for i,(ab,_,_) in enumerate(inputs):
        for x,ptr in zip(ab,w.ins[i][0][:2],strict=True):
            v=w.np.empty_like(x)
            w.cu('cuMemcpyDtoH_v2',device.P(v.ctypes.data),ptr,device.U(v.nbytes))
            need(w.np.array_equal(v,x),'source readback')
            count+=1
    doc['verified_inputs']=count
def device_run(inputs,images,quiet,eng,recipe,doc):
    import observer,clients
    with ExitStack() as monitor:
        pair=paired78.Readers(eng,doc)
        watch=clients.install(observer)(monitor,doc,quiet,pair)
        pair.origin=watch.t0
        try:
            watch.ready()
            try:
                with ExitStack() as state:
                    try:collect(state,watch,doc,recipe,images,inputs)
                    finally:
                        watch.guard(True)
                        doc['final_check']=True
                need(doc['seen'],'compute client not seen')
            finally:
                watch.guard(True)
                doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
def prepare(compiler,reference,spec,stage):
    sys.path.insert(0,str(d.base/'r61'))
    import preflight,observer,device
    frozen=x.data()[stage]
    result,inputs=x.d.build(reference,frozen['data']['seeds'])
    need(enc(frozen)==enc(result),'held out numerical reference')
    compiled=preflight.compile_set(compiler,preflight.prepared())
    images={t:compiled[t] for t in p.BASE}
    images.update(p.choose82.compile_picks(compiler))
    need(set(images)==set(spec['arms']) and all(digest(blob)==spec['arms'][k]['image']
        for k,blob in images.items()),'compiler replay')
    quiet,eng=observer.dependencies()
    need(device.STRIDE==16744448 and device.PAD==16384 and c.sizeof(observer.Client)==24,'ABI')
    return images,inputs,quiet,eng
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('compiler','reference'):ap.add_argument(k,type=Path)
    ap.add_argument('stage',choices=STAGES)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--host',action='store_true')
    mode.add_argument('--device',type=Path)
    ap.add_argument('--screen',type=Path)
    ap.add_argument('--matched',type=Path)
    a=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'Windows isolated x64')
    trial=digest(enc(x.protocol()))
    recipe=p.schema()
    if a.host:need(a.screen is a.matched is None,'offline only')
    else:
        need(a.screen is not None and (a.matched is not None)==(a.stage=='drawn'),'required sources')
        chain=grade93.chain(a.screen.read_bytes(),[a.matched.read_bytes()] if a.matched else [])
        screen=chain['screen'];selection=chain['ranked_first'];arm,width=selection
        prev=None
        if a.matched:
            need(chain['stages'][0]['passes'],'matched must pass before random confirmation')
            prev=chain['stages'][0]['source_sha256']
            need(not (x.HERE/('used93-'+arm+'-'+str(width)+'.lock')).exists(),'draws already used')
        dest=a.device.resolve()
        need(dest.name.endswith('.json.gz') and not dest.exists() and dest.parent.is_dir(),'new .json.gz destination')
    images,inputs,quiet,eng=prepare(a.compiler.resolve(strict=True),a.reference.resolve(strict=True),recipe,a.stage)
    images={k:images[k] for k in recipe['arms']}
    print('HOST',a.stage,trial,len(images),len(inputs),flush=True)
    if a.host:return
    import clients
    clients.snapshot(quiet)
    sleep(1.5)
    doc=dict(stage=a.stage,arm=arm,width=width,screen=screen,previous=prev,draws=[],
             code=x.identity(),plan=trial,rows=[],complete=False)
    with dest.open('xb') as stream:
        try:
            device_run(inputs,images,quiet,eng,recipe,doc)
            doc['complete']=True
            analysis=grade93.review_run(doc,a.stage,screen,selection,prev)
            print('TIMING',analysis['timing_usable'],'PASS',analysis['passes'],flush=True)
        except BaseException as exc:
            doc['complete']=False
            doc['exception_type']=type(exc).__name__
            raise
        finally:
            stream.write(gzip.compress(enc(doc),mtime=0))
            print('CLOSED',len(doc['rows']),len(doc['draws']),doc['complete'],flush=True)
if __name__=='__main__':main()
