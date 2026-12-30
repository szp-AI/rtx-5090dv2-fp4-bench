"""Four-shot R75 kernel with one PM interval series on the middle run of each triple."""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
import os,sys,argparse,gzip,ctypes as c,importlib.util,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan103 as p,align103
from plan103 import digest,enc,need,NAMES,METRICS,s,STRIDE,WORDS
import run75,paired75,build75,audit75,form67,device65
from record75 import LENGTH,PAD,pack
def load(f):
    need(f.name=='k780_pm_bounded.py' and not f.is_symlink(),'PM helper')
    raw=f.read_bytes().replace(b'\r\n',b'\n')
    need(digest(raw)==p.PM and b'\r' not in raw,'PM source')
    spec=importlib.util.spec_from_file_location('bounded103',f)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
def catalog(api,m,mode,availability):
    Entry=m.structure(m.P,m.I,c.POINTER(m.S),m.U)
    Info=m.structure(m.P,m.S,m.S,m.S,m.S,m.I,m.I)
    with ExitStack() as stack:
        host=api('ProfilerHostInitialize',m.param(m.Host,mode,b'GB202',availability)).f3
        stack.callback(api,'ProfilerHostDeinitialize',m.param(m.One,host))
        data=api('ProfilerHostGetBaseMetrics',m.param(Entry,host,0))
        need(0<data.f3<65536 and data.f2,'catalog')
        names=sorted(data.f2[j].decode('ascii') for j in range(data.f3))
        need(len(set(names))==len(names) and all(re.fullmatch('[a-zA-Z0-9_]+',k) for k in names),'counter names')
        props={}
        for name in NAMES:
            need(name in names,'missing metric '+name)
            row=api('ProfilerHostGetMetricProperties',m.param(Info,host,name.encode('ascii')))
            need(row.f2 and row.f5==0 and row.f6 in (0,1),'metric type')
            props[name]=dict(description_digest=digest(row.f2),scope=row.f6,
                unit_digest=digest(row.f3 or b''),dimension_digest=digest(row.f4 or b''))
        selected=[s for s in names if 'issued' in s or ('tensor' in s and 'issue' in s)]
        return dict(count=len(names),digest=digest(enc(names)),issued=selected,properties=props)
def assign(api,m,ctx,recipe,doc):
    size=api('PmSamplingGetCounterAvailability',m.param(m.PmAvail,0)).f1
    need(0<size<2**20,'PM image')
    pm=m.buf(size)
    api('PmSamplingGetCounterAvailability',m.param(m.PmAvail,0,size,m.ptr(pm)))
    length=api('ProfilerGetCounterAvailability',m.param(m.Availability,ctx)).f1
    need(0<length<2**20,'range image')
    rng=m.buf(length)
    api('ProfilerGetCounterAvailability',m.param(m.Availability,ctx,length,m.ptr(rng)))
    doc['catalog']=dict(pm=catalog(api,m,1,m.ptr(pm)),ranges=catalog(api,m,0,m.ptr(rng)))
    return pm,rng
def decode(raw,event,ordinal):
    need(raw['ms']==event/10**6 and raw['marker'] is raw['marker_offset'] is None,'event')
    need(raw['grid']==4080 and raw['warps']==2,'launch')
    q=raw['pm']
    need(raw['overflow']==0 and raw['reason']==2 and
        0<len(q)==raw['completed']==raw['populated']<raw['capacity'],'PM decode')
    need(all(x[1]==y[0] for x,y in zip(q,q[1:])),'continuity')
    # Only differences are stored. The first reading may cover an unknown or reversed clock interval.
    grid=[[t1-t0,*values] for t0,t1,*values in q[1:]]
    return dict(tag=raw['tag'],ordinal=ordinal,event_ns=event,reversed=q[0][1]<q[0][0],initial=q[0][2:],
        reason=raw['reason'],overflow=raw['overflow'],period=raw['period'],grid=grid,
        cap=raw['capacity'],bytes=raw['bytes_asked'][raw['capacity']],filled=len(q))

class Study(run75.Experiment):
    def batch(self,phase,index,side,pos,tag,before=None,after=None):
        u=self.u;cu=self.cu
        key,num,grid,w,mode=s.spec(tag);fn=self.func[key]
        origin=self.guard.t0
        begin=tick()-origin
        need(begin<110*10**9,'time budget')
        self.guard.guard()
        params=self.args[index][:num]
        if key!='q0':
            params=[params[0]+[u.U(self.buffer.value+PAD if mode>=2 else 0)]]
            if key=='paired':params[0].append(u.J(mode))
        argv=[(u.P*len(args))(*(c.addressof(v) for v in args)) for args in params]
        cu('cuMemsetD8Async',self.buffer,0x96,u.U(LENGTH),self.stream)
        cu('cuMemsetD8Async',self.out,0x96,u.U(4*STRIDE),self.stream)
        cu('cuStreamSynchronize',self.stream)
        need((phase=='pm')==(before is not None)==(after is not None),'mode')
        if before:before()
        k0=tick()-origin
        cu('cuEventRecord',self.start,self.stream)
        for arg in argv:
            cu('cuLaunchKernel',fn,grid,1,1,w*32,1,1,0,self.stream,arg,None)
        cu('cuEventRecord',self.stop,self.stream)
        cu('cuStreamSynchronize',self.stream)
        k1=tick()-origin
        if after:after()
        ms=u.F()
        cu('cuEventElapsedTime',c.byref(ms),self.start,self.stop)
        event=round(ms.value*10**6)
        need(0<event<1200*10**6 and 0<k1-k0<1400*10**6 and 999*event<=1000*(k1-k0)+2000000,'clock')
        self.guard.guard()
        cu('cuMemcpyDtoH_v2',u.P(self.actual.ctypes.data),self.out,u.U(4*STRIDE))
        self.compare(index)
        cu('cuMemcpyDtoH_v2',u.P(self.trace.ctypes.data),self.buffer,u.U(LENGTH))
        marks=pack(self.np,self.trace,key,w,mode,event,k1-k0)
        stop=tick()-origin
        return dict(phase=phase,index=index,side=side,pos=pos,tag=tag,count=4,launches=num,grid=grid,
            mode=mode,warps=w,markers=marks,include_start=begin,begin_ns=k0,end_ns=k1,checked_ns=stop,wall_ns=k1-k0,
            event_ns=event,with_checks_ns=stop-begin,words=4*WORDS,errors=0,boundaries=True)


def collect(stack,api,m,watch,doc,recipe,images,inputs):
    lib=c.WinDLL(str(watch.q.SYS/'nvcuda.dll'))
    m.check(lib,'cuInit',0)
    api('ProfilerInitialize',m.param(m.Empty))
    stack.callback(api,'ProfilerDeInitialize',m.param(m.Empty))
    w=Study(stack,watch,doc,*images,inputs)
    ctx=m.P()
    w.cu('cuCtxGetCurrent',m.ref(ctx));need(ctx.value,'context')
    pm,range_image=assign(api,m,ctx,recipe,doc)
    config=m.configure(api,stack,m.ptr(pm),METRICS)
    doc['configuration']=len(config[2])
    sequence(w,doc,recipe,m,api,config)

def sequence(w,doc,recipe,m,api,config):
    period=p.PERIOD
    for j,row in enumerate(recipe['schedule']):
        phase,index,side,pos,tag=row
        if phase!='pm':
            doc['rows'].append(w.batch(*row))
            continue
        item=(tag,4080,2)
        def execute(name,blocks,width,start,end):
            need((name,blocks,width)==item and len(doc['rows'])==j,'association')
            record=w.batch(*row,before=start,after=end)
            doc['rows'].append(record)
            return record['event_ns']/10**6,None,None
        while True:
            try:
                raw=m.sample_pm(api,*config,execute,item,period,p.DURATION)
                break
            except RuntimeError as exc:
                if not re.fullmatch(r'PM resize [0-9]+',str(exc)):raise
                new=int(str(exc).split()[-1])
                need(not doc['profiles'] and len(doc['rows'])==j and period<new<=p.MAXIMUM,'period')
                period=new
        sample=decode(raw,doc['rows'][j]['event_ns'],j)
        doc['profiles'].append(sample)
        align103.grid(sample,tag)
        n=len(doc['profiles'])
        if n==1 or not n%16:print('PM verified',n,period,sample['filled'],flush=True)
    doc['final_inputs']=w.verify_inputs()
def device_run(api,m,inputs,images,quiet,eng,recipe,doc):
    import observer,clients
    with ExitStack() as monitor:
        pair=paired75.Readers(eng,doc)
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
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('compiler','reference','cupti','helper'):ap.add_argument(k,type=Path)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--host',action='store_true')
    mode.add_argument('--device',type=Path)
    a=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'Windows x64')
    m=load(a.helper.resolve(strict=True));m.check_planner()
    recipe=p.plan()
    _,expected=audit75.controls()
    p0,inputs0,_=s.a.prior.controls()
    info,binary=build75.build(a.compiler.resolve(strict=True))
    need(enc(expected)==enc(info),'recompiled controls')
    result,inputs=form67.references(a.reference.resolve(strict=True),p0)
    need(result==inputs0 and len(inputs)==8,'references')
    images=(info['images'],binary)
    import observer
    quiet,eng=observer.dependencies()
    import clients,audit103
    with ExitStack() as suite:
        api=device65.suitectx(suite,m,a.cupti.resolve(strict=True))
        with ExitStack() as ctx:
            _,arr,cfg=m.configure(api,ctx,None,METRICS)
            need(len(arr)==4 and len(cfg)>0,'host plan')
            catalogs=dict(pm=catalog(api,m,1,None),ranges=catalog(api,m,0,None))
            host_cfg=len(cfg)
            print('HOST',digest(enc(recipe)),host_cfg,[(k,v['count'],len(v['issued'])) for k,v in catalogs.items()],flush=True)
        if a.host:return
        dest=a.device.resolve()
        need(dest.name.endswith('.json.gz') and not dest.exists() and dest.parent.is_dir(),'new destination')
        clients.snapshot(quiet)
        sleep(1.5)
        doc=dict(code=p.sources(),hardware_inputs=audit75.pins(),plan=digest(enc(recipe)),host_size=host_cfg,host=catalogs,rows=[],profiles=[],complete=False)
        with dest.open('xb') as stream:
            try:
                device_run(api,m,inputs,images,quiet,eng,recipe,doc)
                doc['complete']=True
                report=audit103.check(doc)
                print('CHECKED',report['timing_usable'],report['verified_pm'],report['matched_clocks'],flush=True)
            except BaseException as exc:
                doc['complete']=False
                doc['exception_type']=type(exc).__name__
                raise
            finally:
                stream.write(gzip.compress(enc(doc),compresslevel=4,mtime=0))
                print('CLOSED',len(doc['rows']),len(doc['profiles']),doc['complete'],flush=True)
if __name__=='__main__':main()