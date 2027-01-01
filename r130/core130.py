"""Instrument the R61 numeric and R96 timed entries with R118 readback checks."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick,sleep
import base64,ctypes as c,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents130 import schedule as p,runner,study,receiver,paired,need,enc,sha
from plan130 import expected
STRIDE,BODY,PAD=receiver.STRIDE,receiver.BODY,receiver.PAD
class Receiver(receiver.Receiver):
    def __init__(self,es,watch,doc,arms,images,buffers,epoch,stage):
        import device as u,numpy as np
        need(u.STRIDE==STRIDE and u.PAD==PAD and stage in ('basis','partial','trial'),'layout')
        self.np=np
        self.numeric=stage!='trial'
        self.watch=watch;self.doc=doc;self.arms=arms
        self.raw,self.stream,self.start,self.stop,self.fs,caps,alloc=u.card(es,arms,images,watch.q.SYS)
        epoch.mark(False)
        doc['device_capacity']=caps
        self.out=alloc(4*STRIDE)
        self.host=np.empty(STRIDE,'u1')
        self.stats=receiver.counters()
        self.case=None;self.cursor=None;self.gold={};self.rows={}
        self.ins=receiver.Index(self)
        self.lo=0
        self.buffers=buffers[self.lo:]
        need(len(self.buffers)=={'basis':45,'partial':4,'trial':9}[stage],'input count')
        for i,(ab,y,n) in enumerate(self.buffers,start=self.lo):
            need(len(ab)==2 and y.nbytes==BODY and n==(32768 if i or stage=='partial' else 1),'buffer shape')
            src=[receiver.start(np,self.raw,alloc,x) for x in ab]
            self.stats['loaded']+=len(src)
            self.stats['returned']+=len(src)
            self.gold[i]=y.view('<u4').reshape(-1)
            self.rows[i]=[src+[u.U(self.out.value+PAD+j*STRIDE),u.J(n)] for j in range(4)]
        watch.guard(True)
    def transfer(self,f,a):
        # R61 builds U(out+0) instead of retaining the original U object for count 1.
        if self.numeric and f=='cuMemcpyDtoH_v2':
            import device as u
            need(len(a)==3 and type(a[1]) is u.U and a[1].value==self.out.value,'numeric return base')
            a=a[0],self.out,a[2]
        super().transfer(f,a)
def one(w,source,row):
    import device as u
    mode,i,j,tag,grid,nt,n,h=row
    want=expected(source,row)
    need(w.arms[tag]['grid']==grid and w.arms[tag]['nt']==nt,'profile')
    w.gold[i]=want.view('<u4').reshape(-1)
    w.rows[i][0][3]=u.J(n)
    need(w.rows[i][0][3].value==n,'round count')
    w.expect(i,w.gold[i],None,False)
    v=u.Work.run(w,mode,i,j,tag,1)
    actual=sha(memoryview(w.host)[PAD:-PAD])
    need(actual==h,'device result digest')
    v.update(grid=grid,nt=nt,rounds=n,result=actual)
    w.doc['rows'].append(v)
def numeric(stack,watch,epoch,doc,data,k):
    q=data['plan'][k]
    inputs=data['rows'][k]
    w=Receiver(stack,watch,doc,q['arms'],data['images'],inputs[0],epoch,k)
    p.capacity(q,doc['device_capacity'])
    for row in q['order']:
        one(w,inputs,row)
        if len(doc['rows'])%128==0:print('Verified',k,len(doc['rows']),flush=True)
    return w.finish()
def profile(stack,watch,epoch,doc,data,k):
    spec=data['plan'][k]
    m,api,_=data['profiler']
    u=c.WinDLL(str(watch.q.SYS/'nvcuda.dll'))
    m.check(u,'cuInit',0)
    api('ProfilerInitialize',m.param(m.Empty))
    stack.callback(api,'ProfilerDeInitialize',m.param(m.Empty))
    w=Receiver(stack,watch,doc,spec['arms'],data['images'],data['rows'][k],epoch,k)
    need(doc['proof_capacity']==doc['device_capacity'],'capacity mismatch')
    p.capacity(spec,doc['device_capacity'])
    ctx=m.P()
    w.cu('cuCtxGetCurrent',m.ref(ctx))
    need(ctx.value,'current context')
    size=api('ProfilerGetCounterAvailability',m.param(m.Availability,ctx)).f1
    need(0<size<2**24,'availability size')
    image=m.buf(size)
    api('ProfilerGetCounterAvailability',m.param(m.Availability,ctx,size,m.ptr(image)))
    doc['availability_bytes']=size
    doc['device_sizes']=runner.plans(m,api,m.ptr(image))
    runner.timing(w,doc)
    for g in spec['order']:
        order=[(tag,g['index'],j) for j,tag in enumerate(g['tags'])]
        def execute(tag,index,slot,push=None,pop=None):
            return runner.launch(w,doc,'profiled',index,slot,tag,push,pop)
        bundle=m.capture(api,ctx,image,runner.columns(g['mode']),order,execute,lambda:None,True)
        bundle['event_ns']=bundle.pop('ms')
        doc['groups'].append(bundle)
        study.counters(g,bundle,doc['rows'][-16:])
        print('Ranges',k,len(doc['groups']),len(doc['rows']),flush=True)
    return w.finish()
def acquire(data,k,doc,identity):
    import observer,clients,paired78
    clients.snapshot(data['quiet'])
    sleep(1.5)
    frame=paired.epoch.Epoch(identity,data['eng'])
    with ExitStack() as monitor:
        pair=paired78.Readers(frame.source,doc)
        watch=clients.install(observer)(monitor,doc,data['quiet'],pair)
        pair.origin=watch.t0
        frame.bind(watch)
        try:
            watch.ready()
            try:
                with ExitStack() as stack:
                    try:
                        collect=numeric if k!='trial' else profile
                        stats=collect(stack,watch,frame,doc,data,k)
                        frame.mark(True)
                    finally:
                        watch.guard(True)
                        doc['final_check']=True
                need(doc['seen'],'missing active client')
            finally:
                watch.guard(True)
                doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
    return stats,frame.finish(),frame.bound
def blank(data,k,raw=None,capacity=None):
    common=dict(code=p.source(),plan=sha(enc(data['plan'][k])),complete=False,rows=[])
    if k!='trial':return dict(common,input_readback=[])
    need(raw and capacity,'original proof')
    return dict(common,validation=base64.b64encode(raw).decode('ascii'),proof_capacity=capacity,
                draws=[],host_sizes=data['profiler'][2],groups=[])
