"""Read-only power checks and CUPTI 13.3 PM sampling of seven pinned synthetic kernels.
Windows x64. No settings, network, external processes or automatic miner control.
Call with --check for CPU-only validation, --device for short device measurements.
"""
import argparse,ctypes as c,hashlib,json,math,os,random,time
from contextlib import ExitStack
from pathlib import Path

DLL={
 'cupti64_2026.2.0.dll':'b9801f0da0c72d794c73468cfa7faa567b1c3ff6d64359b050d0bea3d45cad46',
 'nvperf_host.dll':'a4bc193c57361dd7efc5249c87f04c21bfec095903c50b2ac5a4e25fa60d1fea',
 'nvperf_target.dll':'795c9594835abf39f0930fa03b3ce04428e32df6a757c68401c8b075da44e610',
 'pcsamplingutil.dll':'a387aba4be91d8f12c6f712b5a10b8a68110a5c6fbb6f41c925b1eab09ebc2c3',
 'checkpoint.dll':'aea4aad74a06031d4a1c87bb7e9c08e522d1d5a45b592f369dd85328ee8fd2b0'}
INPUT={
 'watch16.cubin':'762fe97bb54399443d6fa101e88fbff577a4044d1c0e3d28d6d3610ff509d4fe',
 'upstream.cubin':'c8b39af0e3feb0ffaa009b62f6218f660de8267e3cbbb4a6d2acfd7ba5727ec5',
 'int8.cubin':'e31f7ae15757ae8278f8f40db8985e1f7e58a25f681c3a57bfeabf7cd0237e77',
 'fp4.cubin':'f85e34e7ee410dea2de26df6122b3af1b6ee62164cd2628521cce5608ec76d11',
 'h16.cubin':'bd1be01fdaf332461dc16bf624cbfb1915142e8aa5381e69268dac76365c6319',
 'h32.cubin':'36cfb056377a42290d0e2dc9d009621d0093f2a199fb540bc979f6dd3e0e3e31',
 'scalar.cubin':'fd9bc786f096bbeccfdc269b501ec9d11a143aa4ae47c73b2978a14de876d5d0',
 'a.bin':'4f27fd429c45c4a79a6f5fe15c42716c589101f9f86af6497b6f58ce2625d056',
 'b.bin':'c3d063d5fe6189e48dd6de0425c85000eedf4ac01cb56a09b24ee636eddf2de5',
 'pairs.bin':'bb7618eea451cb0d9d36be8f6504fe1fc286b731b00a579fd46a4484d033e06d'}
EXPECTED='4f421359369fbd000f8bc63114112ac0489c7e2718eced75c2adf10842798771'
SYS=Path(os.environ['SystemRoot'])/'System32'
U,P,I,J,H,B,S,F=c.c_size_t,c.c_void_p,c.c_int,c.c_uint,c.c_uint16,c.c_ubyte,c.c_char_p,c.c_float
ref=c.byref
base=[('size',U),('priv',P)]
class Kernel(c.Structure):
    _fields_=[(n,U) for n in ('a','b','pairs','corr')]+[(n,I) for n in ('m','n','k')]+[
        (n,U) for n in ('key','target','count','ids')]+[('cap',I),('ctrl',U),('tile0',I),('tile1',I)]


def structure(*types):
    return type('Params',(c.Structure,),{'_fields_':base+[('f'+str(i),t) for i,t in enumerate(types)]})


def param(kind,*values):
    key,t=kind._fields_[-1]
    return kind(getattr(kind,key).offset+c.sizeof(t),None,*values)


Empty=structure()
Availability=structure(P,U,P,B)
Host=structure(I,S,P,P,S)
One=structure(P)
Enable=structure(P,P)
Add=structure(P,c.POINTER(S),U)
ConfigSize=structure(P,U)
Config=structure(P,U,P)
Passes=structure(U,P,U)
DataSize=structure(P,c.POINTER(S),U,U,J,U)
Setup=structure(P,U,P,U,P,I,I,U,H,H,U,H)
Stop=structure(P,U,U,B)
DataInfo=structure(P,U,U)
Info=structure(P,U,U,S,S)
Push=structure(P,S)
Eval=structure(P,P,U,U,c.POINTER(S),U,c.POINTER(c.c_double))
common=['sm__cycles_elapsed.sum','sm__cycles_active.sum']
issue=['sm__issue_active.sum','smsp__warps_eligible.sum','smsp__warps_active.sum']
tensor='sm__pipe_tensor_cycles_active.sum'
conflict='l1tex__data_bank_conflicts_pipe_lsu_mem_shared_op_ld.sum'
import gzip
subpipe='sm__pipe_tensor_subpipe_imma_cycles_active_realtime.sum'
pmcommon=common+[conflict,subpipe]
groups={'count':pmcommon+['sm__inst_executed_pipe_tensor.sum'],
        'pipe':pmcommon+[tensor],
        'eligible':pmcommon+['smsp__warps_eligible.sum'],
        'issue':pmcommon+['sm__issue_active.sum','sm__inst_issued.sum']}
PmAvail=structure(U,U,P)
PmEnable=structure(U,P)
PmSetup=structure(P,U,P,U,U,I,I)
PmSize=structure(P,c.POINTER(S),U,J,U)
PmDecode=structure(P,P,U,I,B)
PmData=structure(P,U,U,U,U)
PmSample=structure(P,P,U,U,U,U)


def need(ok,why):
    if not ok:raise RuntimeError(why)


def verified(path,items):
    out={}
    for n,h in items.items():
        data=(path/n).read_bytes()
        need(hashlib.sha256(data).hexdigest()==h,'mismatch '+n)
        out[n]=data
    return out


def buf(length):
    need(0<length<=96*1024*1024,'allocation size')
    return c.create_string_buffer(length)


def ptr(x):return P(c.addressof(x))


def check(lib,name,*args):
    rc=getattr(lib,name)(*args)
    need(rc==0,name+' '+str(rc))


def setup_api(lib):
    def api(key,params):
        fn='cupti'+key
        code=getattr(lib,fn)(ref(params))
        if code:
            msg=S()
            lib.cuptiGetResultString(code,ref(msg))
            raise RuntimeError(fn+' '+str(code)+' '+str(msg.value))
        return params
    return api


def configure(api,stack,availability,names):
    def ph(key,p):return api('ProfilerHost'+key,p)
    host=ph('Initialize',param(Host,1,b'GB202',availability)).f3
    stack.callback(ph,'Deinitialize',param(One,host))
    arr=(S*len(names))(*(n.encode('ascii') for n in names))
    ph('ConfigAddMetrics',param(Add,host,arr,len(names)))
    length=ph('GetConfigImageSize',param(ConfigSize,host)).f1
    config=buf(length)
    ph('GetConfigImage',param(Config,host,length,ptr(config)))
    npass=ph('GetNumOfPasses',param(Passes,length,ptr(config))).f2
    need(npass==1,'not single-pass '+str(npass))
    return host,arr,config


def meter(es):
    lib=c.WinDLL(str(SYS/'nvml.dll'))
    def fn(k,*args):check(lib,'nvml'+k,*args)
    fn('Init_v2')
    es.callback(fn,'Shutdown')
    handle=P()
    fn('DeviceGetHandleByIndex_v2',0,ref(handle))
    def sample():
        def get(n,*args,t=J):
            out=t()
            fn('DeviceGet'+n,handle,*args,ref(out))
            return out.value
        u=(J*2)()
        fn('DeviceGetUtilizationRates',handle,ref(u))
        r=dict(W=get('PowerUsage')/1000,limit=get('PowerManagementLimit')/1000,
               C=get('Temperature',0),util=u[0],clock=get('ClockInfo',1),
               flags=get('CurrentClocksThrottleReasons',t=U))
        need(r['limit']==400 and r['C']<70 and not r['flags']&(8|32|64|128),'guard '+str(r))
        return r
    return sample


def kernels(es,cu,images):
    functions={}
    for file,b in images.items():
        if not file.endswith('.cubin'):continue
        tag=file.split('.')[0]
        m=P()
        f=P()
        cu('cuModuleLoadData',ref(m),S(b))
        es.callback(cu,'cuModuleUnload',m)
        cu('cuModuleGetFunction',ref(f),m,b'probe')
        sh=96272 if tag in ('upstream','watch16') else 65536
        cu('cuFuncSetAttribute',f,8,sh)
        functions[tag]=(f,sh)
    def alloc(n,b=None):
        p=U()
        cu('cuMemAlloc_v2',ref(p),U(n))
        es.callback(cu,'cuMemFree_v2',p)
        if b is not None:cu('cuMemcpyHtoD_v2',p,S(b),U(n))
        return p
    def upload(k):return alloc(len(images[k]),images[k]).value
    out=buf(1360*16*8*32*4)
    trace=alloc(len(out))
    zero=alloc(64,bytes(64))
    ctrl=alloc(4,bytes(4))
    matrix=Kernel(upload('a.bin'),upload('b.bin'),upload('pairs.bin'),zero.value,
                  5440,10240,65536,0,0,0,trace.value,0,ctrl.value,0,1360)
    stamps=alloc(1360*33*16)
    count=alloc(4)
    stream=P()
    cu('cuStreamCreate',ref(stream),1)
    es.callback(cu,'cuStreamDestroy_v2',stream)
    start,end=P(),P()
    for ev in (start,end):
        cu('cuEventCreate',ref(ev),0)
        es.callback(cu,'cuEventDestroy_v2',ev)
    def run(tag,grid,warps,before=None,after=None):
        f,sh=functions[tag]
        if tag in ('upstream','watch16'):
            cu('cuMemsetD8Async',trace,165,U(len(out)),stream)
            matrix.count=stamps.value if tag=='watch16' else 0
            args=[matrix]
        else:
            a,b=(0x17131d0d,0x14191b17) if tag=='int8' else (0x22222222,)*2 if tag=='fp4' else (0x3c003c00,)*2
            args=[count,stamps,J(a),J(b),J(0x44444444),J(0x38383838),F(1)]
            cu('cuMemsetD8Async',count,0,U(4),stream)
        argv=(P*len(args))(*(c.addressof(q) for q in args))
        cu('cuStreamSynchronize',stream)
        if before:before()
        cu('cuEventRecord',start,stream)
        cu('cuLaunchKernel',f,grid,1,1,warps*32,1,1,sh,stream,argv,P())
        cu('cuEventRecord',end,stream)
        cu('cuEventSynchronize',end)
        if after:after()
        ms=F()
        cu('cuEventElapsedTime',ref(ms),start,end)
        need(0<ms.value<550,'event time')
        if tag in ('upstream','watch16'):
            cu('cuMemcpyDtoH_v2',out,trace,U(len(out)))
            need(hashlib.sha256(out.raw).hexdigest()==EXPECTED,'K780 output')
        else:
            got=J()
            cu('cuMemcpyDtoH_v2',ref(got),count,U(4))
            need(got.value==grid*warps*32,'arithmetic result')
        timings=None
        if tag!='upstream':
            a,b=(1360,33) if tag=='watch16' else (170,129)
            stamps_host=(U*(a*b*2))()
            cu('cuMemcpyDtoH_v2',stamps_host,stamps,U(c.sizeof(stamps_host)))
            records=[]
            sm=[]
            for i in range(a):
                row=stamps_host[2*i*b:2*(i+1)*b:2]
                sid={j>>32 for j in stamps_host[2*i*b+1:2*(i+1)*b:2]}
                need(row[0]>0 and all(x<y for x,y in zip(row,row[1:])),'timestamps')
                need(len(sid)==1,'SM migration')
                records.append(row)
                sm.append(sid.pop())
            need(len(set(sm))==grid and sm==sm[:grid]*(a//grid),'SM placement')
            base_time=min(x[0] for x in records)
            timings=dict(sm=sm,start=[x[0]-base_time for x in records],
                          ns=[[r-l for l,r in zip(x,x[1:])] for x in records])
        return ms.value,timings,base_time if timings else None
    return run

def budget(ask):
    """Ask the enabled device for byte sizes. Never allocate beyond the existing bound."""
    for cap in (1536,1152,896,768,640,512,384,256,192,128,96,64):
        size=ask(cap)
        need(size>0,'PM invalid byte count '+str(size))
        if size<=96*1024*1024:return cap,size
    raise RuntimeError('PM cannot fit 64 samples: '+str(size))


def choose_period(ms,cap,minimum):
    want=math.ceil((1.2*ms+1.5)*1e6/(cap-4))
    return max(minimum,8000*math.ceil(want/8000))


def check_planner():
    for stride in (4096,16384,65536,98304,131072,262144,524288,1048576):
        cap,size=budget(lambda n:n*stride+1024)
        need(0<size<=96*1024*1024,'budget error')
        for ms in (3,6,13,17,70):
            p=choose_period(ms,cap,16000)
            need(p>=16000 and (cap-4)*p>=(1.2*ms+1.5)*1e6,'duration error')
    for val in (0,96*1024*1024+1):
        try:budget(lambda n:val)
        except RuntimeError:continue
        raise RuntimeError('invalid PM size accepted')
    print('bounded planning checks OK')


def sample_pm(api,host,arr,cfg,run,item,period,warm):
    def pm(key,p):return api('PmSampling'+key,p)
    with ExitStack() as es:
        obj=pm('Enable',param(PmEnable,0)).f1
        es.callback(pm,'Disable',param(One,obj))
        asked={}
        def request(n):
            asked[n]=pm('GetCounterDataSize',param(PmSize,obj,arr,len(arr),n)).f4
            return asked[n]
        # Size queries use the enabled PM object. Configure first for driver compatibility.
        pm('SetConfig',param(PmSetup,obj,len(cfg),ptr(cfg),16*1024*1024,period,1,0))
        request(6144)  # Record the original request in bytes, without allocating it.
        cap,size=budget(request)
        suggested=choose_period(warm,cap,period)
        if suggested>period:raise RuntimeError('PM resize '+str(suggested))
        raw=buf(size)
        pm('CounterDataImageInitialize',param(Config,obj,size,ptr(raw)))
        active=False
        def begin():
            nonlocal active
            pm('Start',param(One,obj))
            active=True
        def end():
            nonlocal active
            active=False
            pm('Stop',param(One,obj))
        try:ms,times,t0=run(*item,begin,end)
        finally:
            if active:end()
        decoded=pm('DecodeData',param(PmDecode,obj,ptr(raw),size))
        need(decoded.f4==0,'PM overflow')
        need(decoded.f3==2,'PM decode stop '+str(decoded.f3))
        info=pm('GetCounterDataInfo',param(PmData,ptr(raw),size))
        n=info.f4
        need(0<n<cap,'PM samples '+str(n))
        z=[]
        first=None
        for i in range(n):
            s=pm('CounterDataGetSampleInfo',param(PmSample,obj,ptr(raw),size,i))
            if first is None:first=s.f4
            values=(c.c_double*len(arr))()
            api('ProfilerHostEvaluateToGpuValues',param(Eval,host,ptr(raw),size,i,arr,len(arr),values))
            z.append([s.f4-first,s.f5-first]+[v if math.isfinite(v) else None for v in values])
        # Save offsets only. Never assume equal time origins.
        offset=t0-first if t0 is not None and abs(t0-first)<500000000 else None
        return dict(tag=item[0],grid=item[1],warps=item[2],period=period,ms=ms,marker=times,
                    marker_offset=offset,pm=z,overflow=decoded.f4,reason=decoded.f3,
                    capacity=cap,bytes_asked=asked,populated=info.f3,completed=n)


def collect(api,inputs,out,save,wait):
    with ExitStack() as es:
        sample=meter(es)
        lib=c.WinDLL(str(SYS/'nvcuda.dll'))
        def cu(key,*args):check(lib,key,*args)
        cu('cuInit',0)
        n=I()
        cu('cuDeviceGetCount',ref(n))
        need(n.value==1,'one device')
        for key,want in [(16,170),(75,12),(76,0)]:
            cu('cuDeviceGetAttribute',ref(n),key,0)
            need(n.value==want,'SM count or compute capability')
        api('ProfilerInitialize',param(Empty))
        es.callback(api,'ProfilerDeInitialize',param(Empty))
        ctx=P()
        cu('cuDevicePrimaryCtxRetain',ref(ctx),0)
        es.callback(cu,'cuDevicePrimaryCtxRelease_v2',0)
        cu('cuCtxSetCurrent',ctx)
        es.callback(cu,'cuCtxSetCurrent',P())
        length=api('PmSamplingGetCounterAvailability',param(PmAvail,0)).f1
        image=buf(length)
        api('PmSamplingGetCounterAvailability',param(PmAvail,0,length,ptr(image)))
        out['availability_bytes']=length
        chosen={}
        for name,metrics in groups.items():
            try:chosen[name]=configure(api,es,ptr(image),metrics)
            except RuntimeError as e:out['skipped'][name]=str(e)
        need(chosen,'no single-pass configuration')
        print('READY',list(chosen),'waiting for idle GPU',flush=True)
        t=time.monotonic()
        idle=0
        while time.monotonic()-t<wait:
            v=sample()
            idle=idle+1 if v['util']<25 and v['W']<170 else 0
            if idle>=8:break
            time.sleep(.5)
        need(idle>=8,'idle timeout, no kernels launched')
        out['idle']=v
        print('IDLE',v,flush=True)
        run=kernels(es,cu,inputs)
        rng=random.Random(91673)
        cases=[('upstream',170,8),('watch16',170,8),('watch16',34,8)]+[
            (k,170,8) for k in ('int8','fp4','h16','h32','scalar')]
        measured={}
        for item in cases:
            measured[item]=run(*item)[0]
            sample()
        print('RESULTS VERIFIED',flush=True)
        for name,(host,arr,cfg) in chosen.items():
            minimum={}
            failed=0
            rec=out['captures'][name]=dict(metrics=groups[name],rows=[],errors=[])
            for rep in range(3 if name=='count' else 2):
                rng.shuffle(cases)
                for item in cases:
                    if failed>=2:break
                    sample()
                    before_count=len(rec['rows'])
                    period=max(16000 if item[1]==170 else 80000,minimum.get(item,0))
                    for attempt in range(5):
                        try:
                            raw=sample_pm(api,host,arr,cfg,run,item,period,measured[item])
                            rec['rows'].append(dict(rep=rep,**raw,**sample()))
                            failed=0
                            minimum[item]=period
                            break
                        except RuntimeError as e:
                            msg=str(e)
                            if msg.startswith('PM resize '):
                                period=int(msg.split()[-1])
                                continue
                            if not msg.startswith(('cupti','PM ')):raise
                            print(name,'PM error',e,flush=True)
                            rec['errors'].append([rep,item,period,msg])
                            if period>=256000 or attempt>=2:break
                            period*=2
                    if len(rec['rows'])==before_count:failed+=1
                print(name,rep,len(rec['rows']),flush=True)
                if failed>=2:break
            out['last']=sample()
            save()
        need(any(x['rows'] for x in out['captures'].values()),'no completed capture')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path,help='contains inputs and 13.3.35 directories')
    p.add_argument('--device',type=Path,help='run profiling and save to a fresh file')
    p.add_argument('--wait',type=int,default=180,choices=range(10,301),metavar='SECONDS')
    p.add_argument('--check',action='store_true')
    a=p.parse_args()
    need(bool(a.device)!=a.check,'select --check or --device OUTPUT')
    need(c.sizeof(P)==8 and c.sizeof(Kernel)==104 and Kernel.ids.offset==72,'x64 layout')
    root=a.directory.resolve(strict=True)
    inputs=verified(root/'inputs',INPUT)
    dll=root/'13.3.35'
    need({f.name for f in dll.glob('*.dll')}==set(DLL),'unexpected DLL')
    verified(dll,DLL)
    out=dict(cupti=DLL['cupti64_2026.2.0.dll'],inputs=INPUT,expected=EXPECTED,skipped={},captures={})
    with os.add_dll_directory(str(dll)):
        lib=c.WinDLL(str(dll/'cupti64_2026.2.0.dll'))
        api=setup_api(lib)
        for suffix in ['Enable','Disable','GetCounterDataSize','CounterDataImageInitialize','SetConfig',
                       'Start','Stop','GetCounterDataInfo','DecodeData','CounterDataGetSampleInfo']:
            getattr(lib,'cuptiPmSampling'+suffix)
        if a.check:
            check_planner()
            for name,names in groups.items():
                with ExitStack() as es:
                    _,arr,b=configure(api,es,None,names)
                    print('host',name,len(arr),len(b))
            print('validated pinned inputs, no device run')
            return
        with a.device.open('xb') as fp:
            def save():
                data=json.dumps(out,separators=(',',':'),allow_nan=False)
                fp.seek(0)
                fp.write(gzip.compress(data.encode('ascii'),compresslevel=2,mtime=0))
                fp.truncate()
                fp.flush()
            try:collect(api,inputs,out,save,a.wait)
            except Exception as e:
                out['error']=str(e)[:180]
                save()
                raise
            save()
        print('DONE',list(out['captures']),flush=True)


if __name__=='__main__':main()
