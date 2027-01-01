"""Instrument the existing launch and timer functions without changing their candidates or scores."""
import sys,ctypes as c,base64
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
from inputs118 import screens,s,t,p,proof,plans,need,guard,digest,enc,WORDS
from receiver118 import Receiver
def numeric(stack,watch,epoch,doc,data,k):
    q,z,e,v=data['proofs']
    rows,inputs=(q['cases'],z) if k==105 else (e['rows'],v)
    w=Receiver(stack,watch,doc,q['arms'],data['images'],inputs[0],epoch,k)
    p.capacity(q,doc['device_capacity'])
    prior=None
    for row in rows:
        phase,i,j,key,tag,n,state,h=row
        labels=inputs[-1]
        seed=labels[1] if state=='plus' else labels[-1] if state=='minus' else None
        expected=proof.reference(row,inputs,prior)
        w.expect(i,expected,seed,state=='keep')
        result,prior=proof.one(w,q,inputs,prior,row)
        doc['rows'].append(result)
        if len(doc['rows'])%256==0:print('Checked',k,len(doc['rows']),flush=True)
    return w.finish()
def profile(stack,watch,epoch,doc,data,k):
    runner,study=screens()[k]
    spec=data['profiles'][k]
    m,api,_=data['profiler']
    u=c.WinDLL(str(watch.q.SYS/'nvcuda.dll'))
    m.check(u,'cuInit',0)
    api('ProfilerInitialize',m.param(m.Empty))
    stack.callback(api,'ProfilerDeInitialize',m.param(m.Empty))
    w=Receiver(stack,watch,doc,spec['arms'],data['images'],data['inputs'],epoch,k)
    if k==113:
        t.buf.program(w,stack,data['prefixes'])
        watch.guard(True)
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
    doc['device_sizes']=plans(m,api,m.ptr(image))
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
    frame=guard.Epoch(identity,data['eng'])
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
                        collect=numeric if k in (105,116) else profile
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
    if k in (105,116):
        q,_,e,_=data['proofs']
        root=q if k==105 else e
        return dict(plan=digest(enc(root)),code=p.code(),complete=False,rows=[],input_readback=[])
    runner,study=screens()[k]
    spec=data['profiles'][k]
    return dict(validation=base64.b64encode(raw).decode('ascii'),proof_capacity=capacity,code=runner.p.code(),
        draws=[],plan=digest(enc(spec)),host_sizes=data['profiler'][2],rows=[],groups=[],complete=False)
