"""Eight fixed images. Plain launches precede all 288 diagnostic ranges."""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
import argparse,sys,os,ctypes as c,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan83 as p,study83,paired78,fresh83
from plan83 import need,digest,enc,TAGS,MODES,d,columns,SIZES
from device65 import helper,suitectx
def launch(w,doc,phase,index,width,slot,tag,push=None,pop=None):
    import device as u
    origin=w.watch.t0
    np=w.np;cu=w.cu;grid,nt=p.shape(tag,width)
    include=tick()-origin
    need(include<111_000_000_000 and ((phase=='profiled')==(push is not None)==(pop is not None)),'budget or mode')
    w.watch.guard()
    args=(u.P*4)(*(c.addressof(x) for x in w.ins[index][0]))
    cu('cuMemsetD8Async',w.out,0x96,u.U(u.STRIDE),w.stream)
    cu('cuStreamSynchronize',w.stream)
    if push:push()
    try:
        start=tick()-origin
        cu('cuEventRecord',w.start,w.stream)
        submit=tick()-origin
        cu('cuLaunchKernel',w.fs[tag],grid,1,1,nt,1,1,0,w.stream,args,None)
        cu('cuEventRecord',w.stop,w.stream)
        cu('cuStreamSynchronize',w.stream)
        end=tick()-origin
    finally:
        if pop:pop()
    ms=u.F();cu('cuEventElapsedTime',u.ref(ms),w.start,w.stop)
    event=round(ms.value*1e6)
    need(0<event<1_200_000_000 and 0<end-start<1_400_000_000,'times')
    w.watch.guard()
    a=w.host
    cu('cuMemcpyDtoH_v2',u.P(a.ctypes.data),w.out,u.U(u.STRIDE))
    need((a[:u.PAD]==0x96).all() and (a[-u.PAD:]==0x96).all(),'bounds')
    need(np.array_equal(a[u.PAD:-u.PAD].view('<u4'),w.gold[index]),'result')
    done=tick()-origin
    doc['rows'].append(dict(phase=phase,index=index,slot=slot,tag=tag,width=width,grid=grid,nt=nt,submit_ns=submit,inside_ns=end-submit,words=d.WORDS,errors=0,boundaries=True,
        include_start=include,begin_ns=start,end_ns=end,checked_ns=done,wall_ns=end-start,event_ns=event))
    return event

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
    caps={}
    for width in SIZES:
        values={}
        for name in TAGS:
            _,nt=p.shape(name,width)
            val=device.I()
            w.cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',c.byref(val),w.fs[name],nt,device.U(0))
            values[name]=val.value
        caps[str(width)]=values
    doc['capacity']=caps
    study83.check_caps(doc,recipe)
    print('CAPACITY',caps,flush=True)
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
    for row in p.warm():launch(w,doc,*row)
    for j,group in enumerate(recipe['order']):
        mode=group['mode']
        nt=group['nt']
        order=[(tag,group['index'],i) for i,tag in enumerate(group['tags'])]
        if mode=='off':
            for tag,index,i in order:launch(w,doc,'plain',index,nt,i,tag)
        else:
            def execute(tag,index,i,push=None,pop=None):
                return launch(w,doc,'profiled',index,nt,i,tag,push,pop)
            trial=m.capture(api,ctx,image,columns(mode),order,execute,lambda:None,True)
            trial['event_ns']=trial.pop('ms')
            doc['groups'].append(trial)
            study83.counters(group,trial,doc['rows'][-16:])
        if j%3==2:print('BLOCK',mode,j//3+1,len(doc['rows']),flush=True)
    count=0
    for i,(ab,_,_) in enumerate(inputs):
        for x,ptr in zip(ab,w.ins[i][0][:2],strict=True):
            v=w.np.empty_like(x)
            w.cu('cuMemcpyDtoH_v2',device.P(v.ctypes.data),ptr,device.U(v.nbytes))
            need(w.np.array_equal(v,x),'source readback')
            count+=1
    doc['verified_inputs']=count
def device_run(api,m,inputs,images,quiet,eng,recipe,doc):
    import observer,clients
    with ExitStack() as monitor:
        pair=paired78.Readers(eng,doc)
        watch=clients.install(observer)(monitor,doc,quiet,pair)
        pair.origin=watch.t0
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
def prepare(compiler,reference,spec):
    sys.path.insert(0,str(d.base/'r61'))
    import preflight,observer,device
    inputs=fresh83.freeze(reference)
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
    for k in ('compiler','reference','cupti','range_file'):ap.add_argument(k,type=Path)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--host',action='store_true')
    mode.add_argument('--device',type=Path)
    a=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'Windows isolated x64')
    expected=p.manifest()
    recipe=p.schema()
    images,inputs,quiet,eng=prepare(a.compiler.resolve(strict=True),a.reference.resolve(strict=True),recipe)
    images={k:images[k] for k in recipe['arms']}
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
        doc=dict(code=p.sources(),plan=expected['schema_sha256'],host_sizes=sizes,rows=[],groups=[],complete=False)
        with dest.open('xb') as stream:
            try:
                device_run(api,m,inputs,images,quiet,eng,recipe,doc)
                doc['complete']=True
                study83.review_run(doc)
            except BaseException as exc:
                doc['complete']=False
                doc['exception_type']=type(exc).__name__
                raise
            finally:
                stream.write(gzip.compress(enc(doc),mtime=0))
                print('CLOSED',len(doc['rows']),len(doc['groups']),doc['complete'],flush=True)
if __name__=='__main__':main()

