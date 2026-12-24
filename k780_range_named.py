"""Read-only power checks and CUPTI 13.3 range profiling of six pinned synthetic kernels.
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
groups={'joint':common+issue+[tensor,conflict],
        'tensor':common+[tensor,'sm__inst_executed_pipe_tensor.sum'],
        'issue':common+issue,
        'imma':common+issue+['sm__pipe_tensor_subpipe_imma_cycles_active_realtime.sum',conflict]}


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


def ptr(x):return c.cast(x,P)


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
    host=ph('Initialize',param(Host,0,b'GB202',availability)).f3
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
        sh=96272 if tag=='upstream' else 65536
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
    stamps=alloc(170*129*16)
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
        if tag=='upstream':
            cu('cuMemsetD8Async',trace,165,U(len(out)),stream)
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
        if tag=='upstream':
            cu('cuMemcpyDtoH_v2',out,trace,U(len(out)))
            need(hashlib.sha256(out.raw).hexdigest()==EXPECTED,'K780 output')
        else:
            got=J()
            cu('cuMemcpyDtoH_v2',ref(got),count,U(4))
            need(got.value==grid*warps*32,'arithmetic result')
        return ms.value
    return run

def capture(api,ctx,image,names,order,run,sample,manual):
    def rp(key,p):return api('RangeProfiler'+key,p)
    with ExitStack() as es:
        host,arr,cfg=configure(api,es,ptr(image),names)
        obj=rp('Enable',param(Enable,ctx)).f1
        es.callback(rp,'Disable',param(One,obj))
        size=rp('GetCounterDataSize',param(DataSize,obj,arr,len(arr),64,64)).f5
        raw=buf(size)
        rp('CounterDataImageInitialize',param(Config,obj,size,ptr(raw)))
        rp('SetConfig',param(Setup,obj,len(cfg),ptr(cfg),size,ptr(raw),2 if manual else 1,3,64,1,1,0,0))
        times=[]
        rp('Start',param(One,obj))
        try:
            labels=['x%02d_%s_%d_%d'%((i,)+q) for i,q in enumerate(order)]
            for label,q in zip(labels,order):
                push=lambda:rp('PushRange',param(Push,obj,label.encode('ascii')))
                pop=lambda:rp('PopRange',param(One,obj))
                times.append(run(*q,push,pop) if manual else run(*q))
                sample()
        finally:stop=rp('Stop',param(Stop,obj))
        need(stop.f3==1,'pass did not finish')
        dropped=rp('DecodeData',param(ConfigSize,obj)).f1
        need(dropped==0,'dropped range')
        total=rp('GetCounterDataInfo',param(DataInfo,ptr(raw),size)).f2
        dump=[]
        need(0<total<=64,'range count '+str(total))
        for i in range(total):
            try:
                desc=rp('CounterDataGetRangeInfo',param(Info,ptr(raw),size,i,b'/'))
                label=(desc.f4 or b'').decode('ascii',errors='replace')[:128]
            except RuntimeError as e:label=str(e)
            values=(c.c_double*len(arr))()
            try:
                api('ProfilerHostEvaluateToGpuValues',param(Eval,host,ptr(raw),size,i,arr,len(arr),values))
                need(all(math.isfinite(x) for x in values),'invalid counts')
                dump.append(dict(name=label,counters=list(values)))
            except RuntimeError as e:dump.append(dict(name=label,error=str(e)))
        return dict(metrics=names,raw=dump,dropped=dropped,passes=1,planned=labels,ms=times,manual=manual)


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
        driver=I()
        cu('cuDriverGetVersion',ref(driver))
        out['driver_api']=driver.value
        api('ProfilerInitialize',param(Empty))
        es.callback(api,'ProfilerDeInitialize',param(Empty))
        ctx=P()
        cu('cuDevicePrimaryCtxRetain',ref(ctx),0)
        es.callback(cu,'cuDevicePrimaryCtxRelease_v2',0)
        cu('cuCtxSetCurrent',ctx)
        es.callback(cu,'cuCtxSetCurrent',P())
        size=api('ProfilerGetCounterAvailability',param(Availability,ctx)).f1
        image=buf(size)
        api('ProfilerGetCounterAvailability',param(Availability,ctx,size,ptr(image)))
        out['availability_bytes']=size
        chosen={}
        for name,metrics in groups.items():
            try:
                with ExitStack() as sub:configure(api,sub,ptr(image),metrics)
                chosen[name]=metrics
            except RuntimeError as e:out['skipped'][name]=str(e)
        need(chosen,'no one-pass configuration')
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
        rng=random.Random(42271)
        cases=[('upstream',g,8) for g in [34,85,170]]+[(k,170,8) for k in ('int8','fp4','h16','h32','scalar')]+[
               ('int8',170,2),('int8',170,4),('fp4',170,4)]
        for item in cases:
            run(*item)
            sample()
        print('RESULTS VERIFIED',flush=True)
        out['controls']=[]
        for rep in range(3):
            rng.shuffle(cases)
            for tag,g,w in cases:
                ms=run(tag,g,w)
                out['controls'].append(dict(tag=tag,grid=g,warps=w,rep=rep,ms=ms,**sample()))
        save()
        jobs=list(chosen.items())
        if 'tensor' in chosen:jobs.append(('auto_tensor',chosen['tensor']))
        for name,metrics in jobs:
            order=[]
            for rep in range(3):
                rng.shuffle(cases)
                order.extend(cases)
            try:
                rec=capture(api,ctx,image,metrics,order,run,sample,name!='auto_tensor')
                out['captures'][name]=rec
                print('CAPTURE',name,len(rec['raw']),flush=True)
            except RuntimeError as e:
                if not str(e).startswith(('cupti','range count','pass did not','dropped range','invalid counts')):raise
                out['skipped'][name]=str(e)
                print('SKIP',name,str(e),flush=True)
            out['last']=sample()
            save()
        need(out['captures'],'no completed capture')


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
                       'Start','Stop','GetCounterDataInfo','DecodeData','PushRange','PopRange','CounterDataGetRangeInfo']:
            getattr(lib,'cuptiRangeProfiler'+suffix)
        if a.check:
            for name,names in groups.items():
                with ExitStack() as es:
                    _,arr,b=configure(api,es,None,names)
                    print('host',name,len(arr),len(b))
            print('validated pinned inputs, no device run')
            return
        with a.device.open('x',encoding='ascii',newline='\n') as fp:
            def save():
                data=json.dumps(out,separators=(',',':'),allow_nan=False)
                fp.seek(0)
                fp.write(data+'\n')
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
