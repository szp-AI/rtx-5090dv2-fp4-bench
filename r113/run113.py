"""Run only on an independently validated idle device. No clocks or configuration are changed."""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
import argparse,sys,os,ctypes as c,gzip,secrets,base64
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan113 as p,study113,return113 as buf,paired78,proof105,verify105
from run96 import plans
from plan113 import need,digest,enc,TAGS,MODES,d,columns
from device65 import helper,suitectx
def launch(w,doc,phase,index,slot,tag,push=None,pop=None):
    import device as u
    origin=w.watch.t0
    code=p.KEYS[tag]
    grid=w.arms[code]['grid'];nt=w.arms[code]['nt']
    include=tick()-origin
    need(include<111*10**9 and ((phase=='profiled')==(push is not None)==(pop is not None)),'budget or mode')
    w.watch.guard()
    cu=w.cu
    argv=proof105.params(w,index,p.sequence(index,tag))
    gold,steps=buf.prepare(w,index,tag,len(argv))
    proof105.load_initial(w,None,'clear')
    if push:push()
    try:
        start=tick()-origin
        cu('cuEventRecord',w.start,w.stream)
        submit=tick()-origin
        copied=buf.submit(cu,w.fs[code],grid,nt,w.stream,argv,steps)
        submitted=tick()-origin
        cu('cuEventRecord',w.stop,w.stream)
        cu('cuStreamSynchronize',w.stream)
        end=tick()-origin
    finally:
        if pop:pop()
    ms=u.F();cu('cuEventElapsedTime',u.ref(ms),w.start,w.stop)
    event=round(ms.value*1e6)
    need(0<event<1200*10**6 and 0<end-start<1400*10**6,'timing')
    w.watch.guard()
    a=w.host
    cu('cuMemcpyDtoH_v2',u.P(a.ctypes.data),w.out,u.U(u.STRIDE))
    need((a[:u.PAD]==0x96).all() and (a[-u.PAD:]==0x96).all(),'bounds')
    need(w.np.array_equal(a[u.PAD:-u.PAD].view('<u4'),w.gold[index]),'result')
    count,nbytes,anchor=p.expected(index,tag)
    need(copied==count and (gold is None)==(anchor is None),'transfers')
    if gold is not None:buf.verify(w.np,w.page,gold)
    done=tick()-origin
    doc['rows'].append(dict(phase=phase,index=index,slot=slot,tag=tag,grid=grid,nt=nt,submit_ns=submit,
        submitted_ns=submitted,inside_ns=end-submit,launches=len(argv),words=d.WORDS,errors=0,boundaries=True,
        reads=count,copied=nbytes,reference=anchor,
        include_start=include,begin_ns=start,end_ns=end,checked_ns=done,wall_ns=end-start,event_ns=event))
    return event
def timing(w,doc):
    for row in p.layout():launch(w,doc,*row)
    print('Layout and warmup',len(doc['rows']),flush=True)
    for row in p.calibrated():launch(w,doc,*row)
    need(len(doc['rows'])==p.DRAW,'all 384 calibrations')
    origin=w.watch.t0
    start=tick()-origin
    labels=p.select(doc['rows'][p.FIRST:])
    decision=tick()-origin
    pairs=p.pairs(labels)
    doc['nominated']=[start,labels,decision]
    print('Pre-draw nomination',labels,flush=True)
    with (p.HERE/'used113.lock').open('xb') as f:
        f.write(enc(dict(plan=doc['plan'],nominated=labels,assigned='one trial')))
        f.flush();os.fsync(f.fileno())
    for i in range(6):
        for j,r in p.probes(i):
            need(len(doc['rows'])==p.DRAW+96*i+j,'previous results')
            begin=tick()-origin
            bit=secrets.randbits(1)
            finish=tick()-origin
            doc['draws'].append([begin,bit,finish])
            launch(w,doc,'draw',i+3,j,pairs[r][bit])
        print('TESTED',i+1,len(doc['rows']),flush=True)
def collect(stack,api,m,watch,doc,recipe,images,inputs,refs):
    import device
    lib=c.WinDLL(str(watch.q.SYS/'nvcuda.dll'))
    m.check(lib,'cuInit',0)
    api('ProfilerInitialize',m.param(m.Empty))
    stack.callback(api,'ProfilerDeInitialize',m.param(m.Empty))
    w=device.Work(stack,watch,doc,recipe['arms'],images,inputs)
    buf.program(w,stack,refs)
    watch.guard(True)
    need(doc['proof_capacity']==doc['device_capacity'],'validation capacity differs')
    print('CAPACITY',p.val.capacity(recipe,doc['device_capacity']),flush=True)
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
        study113.counters(group,result,doc['rows'][-16:])
        print('PROFILED',len(doc['groups']),len(doc['rows']),flush=True)
    count=0
    for i,(ab,_,_) in enumerate(inputs):
        for x,ptr in zip(ab,w.ins[i][0][:2],strict=True):
            v=w.np.empty_like(x)
            w.cu('cuMemcpyDtoH_v2',device.P(v.ctypes.data),ptr,device.U(v.nbytes))
            need(w.np.array_equal(v,x),'source readback')
            count+=1
    doc['verified_inputs']=count
def device_run(api,m,inputs,images,quiet,eng,recipe,doc,refs):
    import observer,clients
    with ExitStack() as monitor:
        pair=paired78.Readers(eng,doc)
        watch=clients.install(observer)(monitor,doc,quiet,pair)
        pair.origin=watch.t0
        try:
            watch.ready()
            try:
                with ExitStack() as state:
                    try:collect(state,api,m,watch,doc,recipe,images,inputs,refs)
                    finally:
                        watch.guard(True)
                        doc['final_check']=True
                need(doc['seen'],'compute client not seen')
            finally:
                watch.guard(True)
                doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
def prepare(compiler,reference,spec):
    import json
    images,quiet,eng=proof105.prepare(compiler,spec)
    info=json.loads((p.ROOT/'r95/inputs95.json').read_bytes())
    dataset,inputs=p.scales.p.numeric95.build(reference,info['data']['seeds'],False)
    need(enc(info['data'])==enc(dataset),'inputs')
    inputs[0]=p.scales.p.probe.acquire()
    need([digest(y.tobytes()) for _,y,_ in inputs]==spec['outputs'],'output anchors')
    return images,inputs,quiet,eng
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('compiler','reference','cupti','range_file'):ap.add_argument(k,type=Path)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--host',action='store_true')
    mode.add_argument('--device',type=Path)
    ap.add_argument('--proof',type=Path)
    a=ap.parse_args()
    need(a.host==(a.proof is None),'proof required for measurement')
    if a.proof:
        import json
        proof=a.proof.resolve(strict=True).read_bytes()
        verify105.audit(proof)
        capacity=json.loads(gzip.decompress(proof))['device_capacity']
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'Windows isolated x64')
    expected=p.manifest()
    recipe=p.schema()
    images,inputs,quiet,eng=prepare(a.compiler.resolve(strict=True),a.reference.resolve(strict=True),recipe)
    images={k:images[k] for k in recipe['arms']}
    refs=buf.references(inputs)
    m=helper(a.range_file.resolve(strict=True))
    with ExitStack() as guards:
        api=suitectx(guards,m,a.cupti.resolve(strict=True))
        sizes=plans(m,api,None)
        print('HOST',expected,sizes,flush=True)
        if a.host:return
        dest=a.device.resolve()
        need(dest.name.endswith('.json.gz') and not dest.exists() and dest.parent.is_dir(),'new .json.gz destination')
        need(not (p.HERE/'used113.lock').exists(),'probe series already used')
        import clients
        clients.snapshot(quiet)  # strict executable classes, CPU interpreters checked in the idle window
        sleep(1.5)
        doc=dict(validation=base64.b64encode(proof).decode('ascii'),proof_capacity=capacity,
            code=p.code(),draws=[],plan=expected['plan'],host_sizes=sizes,rows=[],groups=[],complete=False)
        with dest.open('xb') as stream:
            try:
                device_run(api,m,inputs,images,quiet,eng,recipe,doc,refs)
                doc['complete']=True
                v=study113.review_run(doc)
                print('ADVANCE',v['results']['candidates'],flush=True)
            except BaseException as exc:
                doc['complete']=False
                doc['exception_type']=type(exc).__name__
                raise
            finally:
                stream.write(gzip.compress(enc(doc),mtime=0))
                print('CLOSED',len(doc['rows']),len(doc['groups']),doc['complete'],flush=True)
if __name__=='__main__':main()