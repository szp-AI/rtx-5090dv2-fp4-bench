"""One supervised graph comparison. Caller owns the foreground session and the single assignment lock."""
from pathlib import Path
from contextlib import ExitStack
from types import SimpleNamespace as Box
from time import perf_counter_ns as tick,sleep
import sys,ctypes as ct,os,secrets
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base137 import need,enc,sha,a,b,old,graph,Graph,classic as c,key,rx,io,clients,paired78
import plan137 as p
class Receiver(rx):
    def transfer(self,name,args):
        if name!='cuMemsetD8Async':return super().transfer(name,args)
        import device as u
        need(self.phase=='fill' and self.case[0]==self.cursor and self.case[2:] == (None,False) and
             args[0] is self.out and args[1]==0x96 and args[2].value==io.STRIDE and
             args[3] is self.stream and self.marker==123,'fresh result')
        self.raw(name,*args)
        self.raw(name,u.U(self.out.value+io.PAD),self.marker,u.U(io.BODY),self.stream)
        self.stats['seeded']+=1
        self.phase='compute'
def programs(es,w,doc):
    # Construct the direct and graph versions from exactly the same argument cells.
    source=Box(ins=w.rows)
    w.direct={(i,t):a.proof.params(source,i,graph.sequence(i,t)) for i in range(9) for t in p.TAGS if t not in graph.GRAPHS}
    origin=w.watch.t0
    w.executable={}
    q=dict(start=tick()-origin,build=[],nodes=0,edges=0)
    for i in range(9):
        for t in graph.GRAPHS:
            pack=w.direct[i,graph.tag(t)]
            exe=Graph(es,w.cu,w.stream,w.fs[key(t)],pack)
            w.executable[i,t]=exe
            q['build'].append([i,t,exe.n,*[stamp-origin for stamp in exe.stamps]])
            q['nodes']+=exe.n
            q['edges']+=exe.n-1
    es.callback(w.cu,'cuStreamSynchronize',w.stream)
    q['upload']=tick()-origin
    for v in w.executable.values():v.upload()
    q['sync']=tick()-origin
    w.cu('cuStreamSynchronize',w.stream)
    q['end']=tick()-origin
    doc['setup']=q
    w.watch.guard(True)
def launch(w,doc,phase,i,slot,t,push=None,pop=None):
    import device as u
    origin=w.watch.t0
    module=key(t)
    grid,nt=w.arms[module]['grid'],w.arms[module]['nt']
    begin=tick()-origin
    need(begin<111*10**9 and ((phase=='profiled')==(push is not None)==(pop is not None)),'budget or mode')
    w.watch.guard()
    cells=w.ins[i][0]
    pack=w.direct[i,graph.tag(t)]
    need(all(x is y for x,y in zip(cells[:3],pack[0][0][:3],strict=True)),'active input')
    graph_index=1+i*6+graph.GRAPHS.index(t) if t in graph.GRAPHS else 0
    exe=w.executable[i,t] if graph_index else None
    if exe:need(exe.inputs is pack and exe.n==len(pack) and grid==510 and nt==128,'same parameters')
    a.proof.load_initial(w,None,'clear')
    cu=w.cu
    if push:push()
    try:
        t0=tick()-origin
        cu('cuEventRecord',w.start,w.stream)
        t1=tick()-origin
        if exe:exe.launch()
        else:
            for _,argv in pack:cu('cuLaunchKernel',w.fs[module],grid,1,1,nt,1,1,0,w.stream,argv,None)
        t2=tick()-origin
        cu('cuEventRecord',w.stop,w.stream)
        cu('cuStreamSynchronize',w.stream)
        t3=tick()-origin
    finally:
        if pop:pop()
    ms=u.F()
    cu('cuEventElapsedTime',u.ref(ms),w.start,w.stop)
    event=round(ms.value*1e6)
    need(0<event<1200*10**6 and 0<t3-t0<1400*10**6,'clock size')
    w.watch.guard()
    out=w.host
    cu('cuMemcpyDtoH_v2',u.P(out.ctypes.data),w.out,u.U(u.STRIDE))
    need((out[:u.PAD]==0x96).all() and (out[-u.PAD:]==0x96).all(),'boundary')
    need(w.np.array_equal(out[u.PAD:-u.PAD].view('<u4'),w.gold[i]),'result mismatch')
    done=tick()-origin
    doc['rows'].append(dict(phase=phase,index=i,slot=slot,tag=t,grid=grid,nt=nt,include_start=begin,
         begin_ns=t0,submit_ns=t1,submitted_ns=t2,end_ns=t3,checked_ns=done,event_ns=event,
         wall_ns=t3-t0,inside_ns=t3-t1,launches=len(pack),submissions=1 if exe else len(pack),
         graph_index=graph_index,words=p.WORDS,errors=0,boundaries=True))
    return event
def reserve(label,doc):
    with label.open('xb') as lock:
        lock.write(enc(dict(plan=doc['plan'],review=doc['previous']['review'],selected=doc['nominated'][1],
                            position='one assignment session')))
        lock.flush();os.fsync(lock.fileno())
def timed(w,doc,label):
    for row in p.layout():launch(w,doc,*row)
    print('Checked layouts and warmups',len(doc['rows']),flush=True)
    for row in p.calibrated():launch(w,doc,*row)
    need(len(doc['rows'])==p.DRAW,'balanced')
    origin=w.watch.t0
    begin=tick()-origin
    selected=p.select(doc['rows'][p.FIRST:])
    doc['nominated']=[begin,selected,tick()-origin]
    rivals=p.pairs(selected)
    print('Nominated',selected,flush=True)
    reserve(label,doc)
    for i in range(6):
        for j,k in c.probes(i):
            need(len(doc['rows'])==p.DRAW+144*i+j,'late choice')
            lo=tick()-origin
            bit=secrets.randbits(1)
            hi=tick()-origin
            doc['draws'].append([lo,bit,hi])
            launch(w,doc,'draw',i+3,j,rivals[k][bit])
        print('Completed input',i+3,len(doc['rows']),flush=True)
def profile(es,watch,epoch,doc,data,label):
    spec=data['spec']
    m,api,_=data['profiler']
    lib=ct.WinDLL(str(watch.q.SYS/'nvcuda.dll'))
    m.check(lib,'cuInit',0)
    api('ProfilerInitialize',m.param(m.Empty))
    es.callback(api,'ProfilerDeInitialize',m.param(m.Empty))
    # R113 uses the same nine buffers and defers the one forced setup sample.
    w=Receiver(es,watch,doc,spec['arms'],data['images'],data['inputs'],epoch,113)
    w.marker=spec['marker']
    need(doc['proof_capacity']==doc['device_capacity'],'device capacity changed')
    c.val.capacity(spec,doc['device_capacity'])
    ctx=m.P()
    w.cu('cuCtxGetCurrent',m.ref(ctx))
    need(ctx.value,'current context')
    size=api('ProfilerGetCounterAvailability',m.param(m.Availability,ctx)).f1
    need(0<size<2**24,'availability')
    image=m.buf(size)
    api('ProfilerGetCounterAvailability',m.param(m.Availability,ctx,size,m.ptr(image)))
    doc['availability_bytes']=size
    doc['device_sizes']=a.plans(m,api,m.ptr(image))
    programs(es,w,doc)
    timed(w,doc,label)
    for g in spec['order']:
        order=[(t,g['index'],slot) for slot,t in enumerate(g['tags'])]
        def run(t,i,slot,push=None,pop=None):
            return launch(w,doc,'profiled',i,slot,t,push,pop)
        bundle=m.capture(api,ctx,image,c.columns(g['mode']),order,run,lambda:None,True)
        bundle['event_ns']=bundle.pop('ms')
        doc['groups'].append(bundle)
        old.counters(g,bundle,doc['rows'][-16:])
        print('Ranges',len(doc['groups']),len(doc['rows']),flush=True)
    return w.finish()
def acquire(data,doc,binding,label):
    import observer
    clients.snapshot(data['quiet']);sleep(1.5)
    frame=a.guard.Epoch(binding,data['eng'])
    with ExitStack() as monitor:
        readers=paired78.Readers(frame.source,doc)
        watch=clients.install(observer)(monitor,doc,data['quiet'],readers)
        readers.origin=watch.t0
        frame.bind(watch)
        try:
            watch.ready()
            try:
                with ExitStack() as gpu:
                    try:
                        doc['transfers']=profile(gpu,watch,frame,doc,data,label)
                        frame.mark(True)
                    finally:
                        watch.guard(True)
                        doc['final_check']=True
                need(doc['seen'],'compute context')
            finally:
                watch.guard(True)
                doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
    doc['board']=frame.finish()
    b.paired.audit(doc['board'],doc)
    return frame.bound
