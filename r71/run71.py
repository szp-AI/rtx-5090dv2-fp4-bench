"""One bounded measurement. Requires explicit selection of host or device mode."""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
import argparse,sys,os,ctypes as c,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan71 as p71,study71
from plan71 import need,digest,enc,TAGS,MODES,d,columns
from device65 import launch,helper,suitectx,prepare
def plans(m,api,src):
    sizes={}
    for mode in MODES[1:]:
        with ExitStack() as ctx:
            _,arr,image=m.configure(api,ctx,src,columns(mode))
            need(len(arr)==len(mode) and len(image)>0,'metrics')
            sizes[mode]=len(image)
    return sizes
def collect(stack,api,m,watch,doc,recipe,images,inputs):
    import device
    lib=c.WinDLL(str(watch.q.SYS/'nvcuda.dll'))
    m.check(lib,'cuInit',0)
    api('ProfilerInitialize',m.param(m.Empty))
    stack.callback(api,'ProfilerDeInitialize',m.param(m.Empty))
    w=device.Work(stack,watch,doc,recipe['arms'],images,inputs)
    d.capacity(recipe,doc['device_capacity'])
    ctx=m.P()
    w.cu('cuCtxGetCurrent',m.ref(ctx))
    need(ctx.value,'current context')
    size=api('ProfilerGetCounterAvailability',m.param(m.Availability,ctx)).f1
    need(0<size<2**24,'availability size')
    image=m.buf(size)
    api('ProfilerGetCounterAvailability',m.param(m.Availability,ctx,size,m.ptr(image)))
    doc['availability_bytes']=size
    doc['device_sizes']=plans(m,api,m.ptr(image))
    print('DEVICE PLANS',doc['device_sizes'],flush=True)
    for idx in (0,1,2):
        for i,tag in enumerate(TAGS):launch(w,doc,'warm' if idx else 'layout',idx,i,tag)
    for j,group in enumerate(recipe['order']):
        mode=group['mode']
        order=[(tag,group['index'],i) for i,tag in enumerate(group['tags'])]
        for side in range(3):
            label=p71.phase(mode,side)
            def execute(tag,index,i,push=None,pop=None):
                return launch(w,doc,label,index,i,tag,push,pop)
            if label=='plain':
                for row in order:execute(*row)
                if side==1:doc['groups'].append(None)
            else:
                trial=m.capture(api,ctx,image,columns(mode),order,execute,lambda:None,True)
                trial['event_ns']=trial.pop('ms')
                doc['groups'].append(trial)
                study71.counters(group,trial,doc['rows'][-16:])
        if j%6==5:print('BLOCK',j//6+1,len(doc['rows']),flush=True)
def device_run(api,m,inputs,images,quiet,eng,recipe,doc):
    import observer,clients
    with ExitStack() as monitor:
        watch=clients.install(observer)(monitor,doc,quiet,eng)
        try:
            watch.ready()
            try:
                with ExitStack() as state:
                    try:collect(state,api,m,watch,doc,recipe,images,inputs)
                    finally:
                        watch.guard(True)
                        doc['final_check']=True
                need(doc['seen'],'compute client not seen')
            finally:
                watch.guard(True)
                doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('compiler','reference','cupti','range_file'):p.add_argument(k,type=Path)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--host',action='store_true')
    mode.add_argument('--device',type=Path)
    a=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'Windows isolated x64')
    expected=p71.manifest()
    recipe=p71.schema()
    images,inputs,quiet,eng=prepare(a.compiler.resolve(strict=True),a.reference.resolve(strict=True),recipe)
    m=helper(a.range_file.resolve(strict=True))
    with ExitStack() as guards:
        api=suitectx(guards,m,a.cupti.resolve(strict=True))
        sizes=plans(m,api,None)
        print('HOST',expected,sizes,flush=True)
        if a.host:return
        dest=a.device.resolve()
        need(dest.name.endswith('.json.gz') and not dest.exists() and dest.parent.is_dir(),'new .json.gz destination')
        import clients
        clients.snapshot(quiet)  # strict executable classes, CPU interpreters checked in the idle window
        sleep(1.5)
        doc=dict(code=p71.sources(),plan=expected['schema_sha256'],host_sizes=sizes,rows=[],groups=[],complete=False)
        with dest.open('xb') as stream:
            try:
                device_run(api,m,inputs,images,quiet,eng,recipe,doc)
                doc['complete']=True
                study71.review_run(doc)
            except BaseException as exc:
                doc['complete']=False
                doc['exception_type']=type(exc).__name__
                raise
            finally:
                stream.write(gzip.compress(enc(doc),mtime=0))
                print('CLOSED',len(doc['rows']),len(doc['groups']),doc['complete'],flush=True)
if __name__=='__main__':main()

