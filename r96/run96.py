"""One test of eight FP4 images. Compile-only host mode or a supervised single trial."""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
import argparse,sys,os,ctypes as c,gzip,secrets
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan96 as p,study96,paired78
from plan96 import need,digest,enc,TAGS,MODES,d,columns,PAIRS
from device65 import helper,suitectx
def launch(w,doc,phase,index,slot,tag,push=None,pop=None):
    import device as u
    origin=w.watch.t0
    np=w.np;cu=w.cu;grid,nt=w.arms[tag]['grid'],w.arms[tag]['nt']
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
    doc['rows'].append(dict(phase=phase,index=index,slot=slot,tag=tag,grid=grid,nt=nt,submit_ns=submit,inside_ns=end-submit,words=d.WORDS,errors=0,boundaries=True,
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
def timing(w,doc):
    for row in p.layout():launch(w,doc,*row)
    print('Verified nonuniform scales and warmup',len(doc['rows']),flush=True)
    marker=p.HERE/'used96.lock'
    origin=w.watch.t0
    for i in range(6):
        for j,t in enumerate(p.balanced(i)):launch(w,doc,'plain',i+3,j,t)
        if not i:
            with marker.open('xb') as f:
                f.write(enc(dict(plan=doc['plan'],assigned='one trial')))
                f.flush();os.fsync(f.fileno())
        for j,r in p.probes(i):
            need(len(doc['rows'])==24+400*i+64+j,'prior outputs')
            start=tick()-origin
            bit=secrets.randbits(1)
            finish=tick()-origin
            doc['draws'].append([start,bit,finish])
            launch(w,doc,'draw',i+3,j,PAIRS[r][bit])
        print('TESTED',i+1,len(doc['rows']),flush=True)
def collect(stack,api,m,watch,doc,recipe,images,inputs):
    import device
    lib=c.WinDLL(str(watch.q.SYS/'nvcuda.dll'))
    m.check(lib,'cuInit',0)
    api('ProfilerInitialize',m.param(m.Empty))
    stack.callback(api,'ProfilerDeInitialize',m.param(m.Empty))
    w=device.Work(stack,watch,doc,recipe['arms'],images,inputs)
    print('CAPACITY',p.capacity(recipe,doc['device_capacity']),flush=True)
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
    timing(w,doc)
    for group in recipe['order']:
        order=[(t,group['index'],j) for j,t in enumerate(group['tags'])]
        def execute(tag,index,slot,push=None,pop=None):
            return launch(w,doc,'profiled',index,slot,tag,push,pop)
        result=m.capture(api,ctx,image,columns(group['mode']),order,execute,lambda:None,True)
        result['event_ns']=result.pop('ms')
        doc['groups'].append(result)
        study96.counters(group,result,doc['rows'][-16:])
        print('PROFILED',len(doc['groups']),len(doc['rows']),flush=True)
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
    sys.path[:0]=[str(d.base/k) for k in ('r61','r62','r63')]
    import preflight,observer,device,wide,json
    info=json.loads((d.base/'r95/inputs95.json').read_bytes())
    dataset,inputs=p.numeric95.build(reference,info['data']['seeds'],False)
    need(enc(info['data'])==enc(dataset),'R95 inputs')
    inputs[0]=p.probe.acquire()
    need([digest(y.tobytes()) for _,y,_ in inputs]==spec['outputs'],'output anchors')
    images={'q0':preflight.compile_set(compiler,preflight.prepared())['q0']}
    recipe=spec['arms']['xv32O3']
    data=wide.compile_set(compiler,[recipe['case']],False)
    [row],[image]=data[:2]
    need(row['registers']==recipe['reg'] and row['ptx_sha256']==recipe['ptx'] and
         row['unit_sha256']==recipe['source'] and not (row['loads'] or row['stores'] or row['stack']),'xv control')
    images['xv32O3']=image
    images.update(p.choose95.compile_picks(compiler))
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
        need(not (p.HERE/'used96.lock').exists(),'probe series already used')
        import clients
        clients.snapshot(quiet)  # strict executable classes, CPU interpreters checked in the idle window
        sleep(1.5)
        doc=dict(code=p.source(),draws=[],plan=expected['schema_sha256'],host_sizes=sizes,rows=[],groups=[],complete=False)
        with dest.open('xb') as stream:
            try:
                device_run(api,m,inputs,images,quiet,eng,recipe,doc)
                doc['complete']=True
                v=study96.review_run(doc)
                print('ADVANCE',v['results']['candidates'],flush=True)
            except BaseException as exc:
                doc['complete']=False
                doc['exception_type']=type(exc).__name__
                raise
            finally:
                stream.write(gzip.compress(enc(doc),mtime=0))
                print('CLOSED',len(doc['rows']),len(doc['groups']),doc['complete'],flush=True)
if __name__=='__main__':main()
