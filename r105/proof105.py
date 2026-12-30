"""Guarded numeric validation of retained FP32 results. The device path awards no speed."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick,sleep
import ctypes as c,os,sys,argparse,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan105 as plan,verify105,build104,clients,paired78
from plan105 import need,enc,digest,ROOT,WORDS,lab,scales
def prepare(folder,q):
    sys.path[:0]=[str(ROOT/x) for x in ('r61','r62','r63')]
    import observer,wide,device
    stats,images=build104.build(folder)
    need(digest(enc(stats)+b'\n')==plan.previous.IMAGES,'build manifest')
    case=q['arms']['xv32O3']['case']
    [info],[xv]=wide.compile_set(folder,[case],False)[:2]
    need(not (info['loads'] or info['stores'] or info['stack']),'control build')
    images['xv32O3']=xv
    need(set(images)==set(q['arms']) and all(digest(v)==q['arms'][k]['image'] for k,v in images.items()),'images')
    quiet,eng=observer.dependencies()
    need(device.PAD==16384 and device.STRIDE==16744448 and c.sizeof(observer.Client)==24,'ABI')
    return images,quiet,eng

def inputs_for(q):
    ref=scales.acquire(dict(digests=[r['hashes'] for r in scales.payload()['cases']]))
    ref.extend(lab.acquire(v) for v in lab.ROUTE['samples'])
    labels=lab.make_c()
    need(len(ref)==44 and [[digest(memoryview(z)) for z in ab] for ab,_,_ in ref]==q['inputs'],'inputs')
    need([digest(memoryview(labels[k])) for k in (1,-1)]==q['initial_c'],'C tags')
    upload=[(ab,a,1) if not i else (ab,b,32768) for i,(ab,a,b) in enumerate(ref)]
    return upload,ref,labels

def reference(r,inputs,prior):
    _,ref,labels=inputs
    phase,i,j,k,t,n,state,h=r
    if phase=='signed':
        want=lab.ref(ref[i][1],n,{'clear':0,'plus':1,'minus':-1}[state],labels)
    elif phase=='mixed':
        want=lab.ref(ref[i][1],n,0,labels)
        if state=='keep':
            need(j>0 and prior is not None,'previous C')
            want+=prior
        else:need(j==0 and state=='clear','mixed start')
    else:
        need(n in (1,32768) and state in ('clear','full'),'reference')
        want=ref[i][1 if n==1 else 2].reshape(-1)
    return want
def verify_cpu(q,inputs):
    import numpy as np
    prior=None
    for r in q['cases']:
        prior=reference(r,inputs,prior)
        need(prior.size==WORDS and prior.dtype==np.dtype('<f4') and digest(memoryview(prior))==r[-1],'reference path')
    return len(q['cases'])*WORDS

def params(w,i,items):
    import device as u
    out=[]
    for v in items:
        cell=w.ins[i][0][:3]+[u.J(x) for x in v]
        arg=(u.P*len(cell))(*(c.addressof(t) for t in cell))
        # Retain the argument cells across all asynchronous submissions.
        out.append((cell,arg))
    return out
def load_initial(w,labels,state):
    import device as u
    if state=='keep':return
    need(state in ('clear','plus','minus','full'),'initial C')
    w.cu('cuMemsetD8Async',w.out,0x96,u.U(u.STRIDE),w.stream)
    w.cu('cuStreamSynchronize',w.stream)
    if state in ('plus','minus'):
        a=labels[1 if state=='plus' else -1]
        w.cu('cuMemcpyHtoD_v2',u.U(w.out.value+u.PAD),u.P(a.ctypes.data),u.U(a.nbytes))
        w.cu('cuMemcpyDtoH_v2',u.P(w.host.ctypes.data),w.out,u.U(u.STRIDE))
        need(w.np.array_equal(w.host[u.PAD:-u.PAD].view('<u4'),a.view('<u4')) and
            (w.host[:u.PAD]==0x96).all() and (w.host[-u.PAD:]==0x96).all(),'C upload')
def inspect(w,want,expected):
    import device as u
    b=w.host
    w.cu('cuMemcpyDtoH_v2',u.P(b.ctypes.data),w.out,u.U(u.STRIDE))
    need((b[:u.PAD]==0x96).all() and (b[-u.PAD:]==0x96).all(),'guard words')
    live=b[u.PAD:-u.PAD]
    need(w.np.array_equal(live.view('<u4'),want.view('<u4')),'FP32 mismatch')
    actual=digest(memoryview(live));need(actual==expected,'device result digest')
    return actual
def one(w,q,inputs,prior,r):
    import device as u
    phase,i,j,k,t,n,state,h=r
    cu=w.cu;grid=w.arms[k]['grid'];nt=w.arms[k]['nt']
    start0=w.watch.t0
    include=tick()-start0
    need(include<110*10**9,'budget')
    w.watch.guard()
    want=reference(r,inputs,prior)
    argv=params(w,i,plan.sequence(q,r))
    load_initial(w,inputs[-1],state)
    start=tick()-start0
    cu('cuEventRecord',w.start,w.stream)
    for _,arg in argv:cu('cuLaunchKernel',w.fs[k],grid,1,1,nt,1,1,0,w.stream,arg,None)
    cu('cuEventRecord',w.stop,w.stream)
    cu('cuStreamSynchronize',w.stream)
    end=tick()-start0
    ms=u.F();cu('cuEventElapsedTime',u.ref(ms),w.start,w.stop)
    event=round(ms.value*1e6)
    need(0<event<1200*10**6 and 0<end-start<1400*10**6,'timing')
    w.watch.guard()
    actual=inspect(w,want,h)
    checked=tick()-start0
    item=dict(phase=phase,index=i,slot=j,tag=k,series=t,rounds=n,state=state,result=actual,
       grid=grid,nt=nt,launches=len(argv),words=WORDS,errors=0,boundaries=True,include_start=include,
       begin_ns=start,end_ns=end,checked_ns=checked,event_ns=event,wall_ns=end-start)
    return item,want
def execute(stack,watch,q,images,inputs,doc):
    import device
    w=device.Work(stack,watch,doc,q['arms'],images,inputs[0])
    print('Capacity in warps',plan.capacity(q,doc['device_capacity']),flush=True)
    prior=None
    for record in q['cases']:
        row,prior=one(w,q,inputs,prior,record)
        doc['rows'].append(row)
        if len(doc['rows'])%128==0:print('Verified',len(doc['rows']),flush=True)
    for i,(ab,_,_) in enumerate(inputs[0]):
        for x,ptr in zip(ab,w.ins[i][0][:2],strict=True):
            v=w.np.empty_like(x)
            w.cu('cuMemcpyDtoH_v2',device.P(v.ctypes.data),ptr,device.U(v.nbytes))
            need(w.np.array_equal(v,x),'source readback')
            doc['input_readback'].append(digest(memoryview(v)))
def collect(doc,q,images,inputs,quiet,eng):
    import observer
    with ExitStack() as monitor:
        pair=paired78.Readers(eng,doc)
        watch=clients.install(observer)(monitor,doc,quiet,pair)
        pair.origin=watch.t0
        try:
            watch.ready()
            try:
                with ExitStack() as stack:
                    try:execute(stack,watch,q,images,inputs,doc)
                    finally:
                        watch.guard(True);doc['final_check']=True
                need(doc['seen'],'client not visible')
            finally:
                watch.guard(True);doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('compiler',type=Path)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--host',action='store_true')
    mode.add_argument('--device',type=Path)
    a=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'isolated Windows x64')
    q=plan.schema();m=plan.manifest(q)
    inputs=inputs_for(q)
    images,quiet,eng=prepare(a.compiler.resolve(strict=True),q)
    print('HOST VERIFIED',m,flush=True)
    if a.host:
        print('Full CPU replay',verify_cpu(q,inputs),flush=True)
        return
    f=a.device.resolve()
    need(not f.exists() and f.name.endswith('.json.gz') and f.parent.is_dir(),'new output')
    clients.snapshot(quiet);sleep(1.5)
    doc=dict(code=plan.code(),plan=m['plan'],rows=[],input_readback=[],complete=False)
    with f.open('xb') as dest:
        try:
            collect(doc,q,images,inputs,quiet,eng)
            doc['complete']=True
            verify105.review_run(doc)
        except BaseException as exc:
            doc['complete']=False;doc['exception_type']=type(exc).__name__
            raise
        finally:
            dest.write(gzip.compress(enc(doc),mtime=0))
            print('CLOSED',len(doc['rows']),doc['complete'],flush=True)
if __name__=='__main__':main()