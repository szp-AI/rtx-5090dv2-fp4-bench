"""Five guarded phases. Only an eligible first-place R83 result can enter the two R93 phases."""
from pathlib import Path
from time import perf_counter_ns as now,sleep
from contextlib import ExitStack
import os,ctypes as ct,sys,secrets
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base139 import need,sha,enc,A,B,C,D,draw,numeric,screen,known,locks,u,a,clients,paired78
from receive139 import Checked
def reserve(path,doc,k):
    with path.open('xb') as f:
        item=dict(plan=doc['plan'],assigned='one trial') if k==96 else [doc['screen'],doc['previous'],doc['arm'],doc['width']]
        f.write(enc(item))
        f.flush()
        os.fsync(f.fileno())
def draw_one(w,d):
    lo=now()-w.watch.t0
    bit=secrets.randbits(1)
    hi=now()-w.watch.t0
    d['draws'].append([lo,bit,hi])
    return bit
def certify(w,d,q):
    slots=[]
    for t,_,nt in q['configurations']:
        n=u.I()
        w.cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',ct.byref(n),w.fs[t],nt,u.U(0))
        slots.append(n.value)
    d['capacity']=slots
    numeric.study97.capacity(q,d)
    for mode,i,j,t,g,nt,n,h in A.order(q):
        w.choose(i,t,g,nt,n)
        row=u.Work.run(w,mode,i,j,t,1)
        result=sha(memoryview(w.host)[u.PAD:-u.PAD])
        need(result==h,'complete numerical output')
        row.update(grid=g,nt=nt,rounds=n,result=result)
        d['rows'].append(row)
        if len(d['rows'])%216==0:print('Numeric',len(d['rows']),flush=True)
def one(w,d,phase,i,j,t,width=None,push=None,pop=None):
    if w.k==96:
        need(width is None,'fixed size')
        arm=w.arms[t]
        w.choose(i,t,arm['grid'],arm['nt'],32768 if i else 1)
        return draw.launch(w,d,phase,i,j,t,push,pop)
    g,nt=C.shape(t,width)
    w.choose(i,t,g,nt,32768 if i else 1)
    return screen.launch(w,d,phase,i,width,j,t,push,pop)
def warm(w,d):
    for phase,i,width,j,t in C.warm():one(w,d,phase,i,j,t,width)
def tiles(w,d,path):
    for row in B.layout():one(w,d,*row)
    for i in range(6):
        for j,t in enumerate(B.balanced(i)):one(w,d,'plain',i+3,j,t)
        if not i:reserve(path,d,96)
        for j,h in B.probes(i):
            need(len(d['rows'])==24+400*i+64+j,'draw position')
            bit=draw_one(w,d)
            one(w,d,'draw',i+3,j,B.PAIRS[h][bit])
        print('Tiles',i+1,len(d['rows']),flush=True)
def confirm(w,d,path):
    stage,arm,width=d['stage'],d['arm'],d['width']
    warm(w,d)
    if stage=='matched':
        for phase,i,n,j,t in list(D.scheduled(stage,arm,width,[]))[72:]:one(w,d,phase,i,j,t,n)
    else:
        need(stage=='drawn','phase')
        for j,(i,n,s,pair,prefix) in enumerate(known.z.blocks(arm,width)):
            for offset,t in enumerate(prefix):one(w,d,stage,i,s+offset,t,n)
            need(len(d['rows'])==72+j*9+8,'prefix length')
            if not j:reserve(path,d,stage)
            bit=draw_one(w,d)
            one(w,d,stage,i,s+8,pair[bit],n)
def capacities(w,d,q):
    if w.k==96:B.capacity(q,d['device_capacity']);return
    caps={}
    for width in screen.SIZES:
        values={}
        for t in screen.TAGS:
            _,nt=C.shape(t,width)
            n=u.I()
            w.cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',ct.byref(n),w.fs[t],nt,u.U(0))
            values[t]=n.value
        caps[str(width)]=values
    d['capacity']=caps
    screen.study83.check_caps(d,q)
def profile(w,d,q,prof,path):
    unit=draw if w.k==96 else screen
    m,api,_=prof
    ctx=m.P()
    w.cu('cuCtxGetCurrent',m.ref(ctx))
    need(ctx.value,'current context')
    size=api('ProfilerGetCounterAvailability',m.param(m.Availability,ctx)).f1
    need(0<size<2**24,'availability size')
    raw=m.buf(size)
    api('ProfilerGetCounterAvailability',m.param(m.Availability,ctx,size,m.ptr(raw)))
    d['availability_bytes']=size
    d['device_sizes']=unit.plans(m,api,m.ptr(raw))
    if w.k==96:tiles(w,d,path)
    else:warm(w,d)
    for h in q['order']:
        width=None if w.k==96 else h['nt']
        order=[(t,h['index'],i) for i,t in enumerate(h['tags'])]
        if h['mode']=='off':
            need(w.k==83 and len(order)==64,'balanced square')
            for t,i,j in order:one(w,d,'plain',i,j,t,width)
            continue
        def run(t,i,j,push=None,pop=None):return one(w,d,'profiled',i,j,t,width,push,pop)
        group=m.capture(api,ctx,raw,unit.columns(h['mode']),order,run,lambda:None,True)
        group['event_ns']=group.pop('ms')
        checker=draw.study96 if w.k==96 else screen.study83
        checker.counters(h,group,d['rows'][-16:])
        d['groups'].append(group)
        if len(d['groups'])%3==0:print('Counters',w.k,len(d['groups']),len(d['rows']),flush=True)
def phase(stack,watch,doc,data,epoch,k):
    q=data['plans'][k if k in (97,96) else 83]
    if k in (96,83):
        m,api,_=data['profiler']
        lib=ct.WinDLL(str(watch.q.SYS/'nvcuda.dll'))
        m.check(lib,'cuInit',0)
        api('ProfilerInitialize',m.param(m.Empty))
        stack.callback(api,'ProfilerDeInitialize',m.param(m.Empty))
    arms={t:dict(grid=g,nt=n,reg=r,image=h) for t,(g,n,r,h,_) in q['identity'].items()} if k==97 else q['arms']
    w=Checked(stack,watch,doc,arms,data['images'],data['buffers'][k],epoch,k,data['masks'][k])
    if k==97:certify(w,doc,q)
    else:
        capacities(w,doc,q)
        if k in (96,83):profile(w,doc,q,data['profiler'],locks(96) if k==96 else None)
        else:confirm(w,doc,locks(k,doc['arm'],doc['width']) if k=='drawn' else None)
    return w.finish()
def acquire(doc,data,k,binding):
    import observer
    clients.snapshot(data['quiet']);sleep(1.5)
    epoch=a.guard.Epoch(binding,data['eng'])
    with ExitStack() as monitor:
        readers=paired78.Readers(epoch.source,doc)
        watch=clients.install(observer)(monitor,doc,data['quiet'],readers)
        readers.origin=watch.t0
        epoch.bind(watch)
        try:
            watch.ready()
            try:
                with ExitStack() as gpu:
                    try:
                        counts=phase(gpu,watch,doc,data,epoch,k)
                        epoch.mark(True)
                    finally:
                        watch.guard(True)
                        doc['final_check']=True
                need(doc['seen'],'visible context')
            finally:
                watch.guard(True)
                doc['after_release']=True
        finally:doc['end_ns']=now()-watch.t0
    return epoch.finish(),epoch.bound,counts
