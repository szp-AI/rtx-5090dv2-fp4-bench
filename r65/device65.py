"""One conditional offline/device comparison. No clock or power-setting calls."""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
import argparse,sys,os,ctypes as c,gzip,importlib.util
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import design as d
from design import need,digest,enc,TAGS,MODES,base
def helper(f):
    raw=f.read_bytes()
    need(f.name=='k780_range_named.py' and not f.is_symlink() and
         digest(raw.replace(b'\r\n',b'\n'))==d.loader_digest,'range helper')
    spec=importlib.util.spec_from_file_location('named_cupti',f)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
def prepare(compiler,reference,recipe):
    # Reuse the same independently checked matrix inputs for all four binaries.
    sys.path[:0]=[str(base/k) for k in ('r61','r62','r63')]
    import preflight,observer,review,device,triple,wide
    plan,inputs=preflight.replay(reference,base/'r61/host.json')
    need(plan['inputs']==recipe['data'] and len(inputs)==9,'data')
    compiled=preflight.compile_set(compiler,plan['arms'])
    images={t:compiled[t] for t in TAGS[:2]}
    for tag,module in zip(TAGS[2:],[triple,wide],strict=True):
        a=recipe['arms'][tag]
        data=module.compile_set(compiler,[a['case']],False)
        [row],[image]=data[:2]
        need(a['image']==digest(image)==row['cubin_sha256'] and a['reg']==row['registers'] and
             a['ptx']==row['ptx_sha256'] and a['source']==row['unit_sha256'] and
             not (row['stack'] or row['loads'] or row['stores']),'compiler drift')
        images[tag]=image
    quiet,eng=observer.dependencies()
    need(device.STRIDE==16744448 and device.PAD==16384 and c.sizeof(observer.Client)==24,'ABI')
    return images,inputs,quiet,eng
def suitectx(es,m,dirpath):
    need({v.name for v in dirpath.glob('*.dll')}==set(m.DLL),'library set')
    m.verified(dirpath,m.DLL)
    es.enter_context(os.add_dll_directory(str(dirpath)))
    lib=c.WinDLL(str(dirpath/'cupti64_2026.2.0.dll'),winmode=0x100|0x400|0x800)
    api=m.setup_api(lib)
    for k in ('Enable','Disable','GetCounterDataSize','CounterDataImageInitialize','SetConfig',
              'Start','Stop','GetCounterDataInfo','DecodeData','PushRange','PopRange','CounterDataGetRangeInfo'):
        getattr(lib,'cuptiRangeProfiler'+k)
    return api
def plans(m,api,src):
    sizes={}
    for mode in MODES[1:]:
        with ExitStack() as ctx:
            _,arr,image=m.configure(api,ctx,src,d.columns(mode))
            need(len(arr)==5 and len(image)>0,'metrics')
            sizes[mode]=len(image)
    return sizes
def launch(w,doc,phase,index,slot,tag,push=None,pop=None):
    import device as u
    origin=w.watch.t0
    np=w.np;cu=w.cu;arm=w.arms[tag]
    include=tick()-origin
    need(include<100_000_000_000 and ((phase=='profiled')==(push is not None)==(pop is not None)),'budget or mode')
    w.watch.guard()
    args=(u.P*4)(*(c.addressof(x) for x in w.ins[index][0]))
    cu('cuMemsetD8Async',w.out,0x96,u.U(u.STRIDE),w.stream)
    cu('cuStreamSynchronize',w.stream)
    if push:push()
    try:
        start=tick()-origin
        cu('cuEventRecord',w.start,w.stream)
        cu('cuLaunchKernel',w.fs[tag],arm['grid'],1,1,arm['nt'],1,1,0,w.stream,args,None)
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
    doc['rows'].append(dict(phase=phase,index=index,slot=slot,tag=tag,words=d.WORDS,errors=0,boundaries=True,
        include_start=include,begin_ns=start,end_ns=end,checked_ns=done,wall_ns=end-start,event_ns=event))
    return event
def collect(stack,api,m,watch,doc,recipe,images,inputs):
    import device,analyse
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
        def execute(tag,index,i,push=None,pop=None):
            return launch(w,doc,'plain' if mode=='none' else 'profiled',index,i,tag,push,pop)
        if mode=='none':
            for row in order:execute(*row)
            doc['groups'].append(None)
        else:
            trial=m.capture(api,ctx,image,d.columns(mode),order,execute,lambda:None,True)
            trial['event_ns']=trial.pop('ms')
            doc['groups'].append(trial)
            analyse.counters(group,trial,doc['rows'][-16:])
        if j%6==5:print('FINISHED BLOCK',j//6+1,flush=True)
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
    expected=d.manifest()
    recipe=d.schema()
    images,inputs,quiet,eng=prepare(a.compiler.resolve(strict=True),a.reference.resolve(strict=True),recipe)
    m=helper(a.range_file.resolve(strict=True))
    import analyse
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
        doc=dict(code=analyse.sources(),plan=expected['plan_sha256'],host_sizes=sizes,rows=[],groups=[],complete=False)
        with dest.open('xb') as stream:
            try:
                device_run(api,m,inputs,images,quiet,eng,recipe,doc)
                doc['complete']=True
                analyse.review_run(doc)
            except BaseException as exc:
                doc['complete']=False
                doc['exception_type']=type(exc).__name__
                raise
            finally:
                stream.write(gzip.compress(enc(doc),mtime=0))
                print('CLOSED',len(doc['rows']),len(doc['groups']),doc['complete'],flush=True)
if __name__=='__main__':main()
