"""Finite, read-only NVML observations of the existing workload. Windows x64.
No CUDA context, workload control, network, device identifiers or state changes.
Intervals refer to the host monotonic clock, not the GPU's sampling epoch.
"""
from contextlib import contextmanager
from pathlib import Path
import ctypes as c,os,sys,time,json,csv
I,U,P,J,W=c.c_int,c.c_uint,c.c_void_p,c.c_longlong,c.c_ulonglong
ref=c.byref
class Util(c.Structure):_fields_=[('gpu',U),('mem',U)]
class Number(c.Union):_fields_=[('uint',U),('ull',W),('dbl',c.c_double)]
class Field(c.Structure):
    _fields_=[('fieldId',U),('scopeId',U),('timestamp',J),('latencyUsec',J),('valueType',I),('nvmlReturn',I),('value',Number)]
columns=['index','enter_ns','energy_ns','exit_ns','delta_mJ','limit_mW','enforced_mW','avg_mW','instant_mW','usage_mW',
         'C','util','sm_mhz','mem_mhz','flags','wall_delta_ns']
def need(b,s):
    if not b:raise ValueError(s)
@contextmanager
def device():
    need(sys.platform=='win32' and c.sizeof(P)==8 and c.sizeof(Field)==40 and Field.value.offset==32,'API layout')
    directory=Path(os.environ['WINDIR'])/'System32'
    lib=c.WinDLL(str(directory/'nvml.dll'),winmode=0x800|0x100)
    def bind(name,*params):
        f=getattr(lib,'nvml'+name);f.argtypes=list(params);f.restype=I
        def checked(*args):
            rc=f(*args)
            if rc:raise OSError(name+' code '+str(rc))
        return checked
    init=bind('Init_v2');shutdown=bind('Shutdown')
    init()
    try:
        count=U();handle=P()
        bind('DeviceGetCount_v2',c.POINTER(U))(ref(count));need(count.value==1,'one device')
        bind('DeviceGetHandleByIndex_v2',U,c.POINTER(P))(0,ref(handle))
        def reader(name,kind=U,*args):
            fn=bind('DeviceGet'+name,P,*[U for _ in args],c.POINTER(kind))
            def query():
                value=kind();fn(handle,*args,ref(value));return value.value
            return query
        energy=reader('TotalEnergyConsumption',W);limit=reader('PowerManagementLimit')
        enforced=reader('EnforcedPowerLimit');watts=reader('PowerUsage')
        temp=reader('Temperature',U,0);clock=reader('ClockInfo',U,1);mem=reader('ClockInfo',U,2)
        flags=reader('CurrentClocksThrottleReasons',W)
        usage=bind('DeviceGetUtilizationRates',P,c.POINTER(Util))
        read=bind('DeviceGetFieldValues',P,I,c.POINTER(Field))
        ti=time.perf_counter_ns()
        wall=time.time_ns()
        def sample():
            a=time.perf_counter_ns()
            e=energy()
            b=time.perf_counter_ns()
            x=(Field*2)()
            x[0].fieldId=185;x[1].fieldId=186
            read(handle,2,x)
            need(all(v.fieldId==185+j and v.scopeId==0 and v.nvmlReturn==0 and v.valueType==1
                     for j,v in enumerate(x)),'average and instant fields')
            u=Util();usage(handle,ref(u))
            numbers=[e,limit(),enforced(),x[0].value.uint,x[1].value.uint,watts(),temp(),u.gpu,clock(),mem(),flags()]
            finish=time.perf_counter_ns()
            return [a-ti,b-ti,finish-ti,*numbers,time.time_ns()-wall]
        yield ti,wall,sample
    finally:shutdown()
if __name__=='__main__' and sys.argv[1:]==['--probe']:
    with device() as (t,w,get):
        data=get()
        print(dict(zip(columns,[0,*data[:3],0,*data[4:]])))

def record(target,duration):
    import hashlib
    need(not target.exists() and 30<=duration<=84600,'new local directory and finite seconds')
    target.mkdir()
    step=10**9;actual=0
    with device() as (t,w,get):
        with (target/'power.csv').open('x',encoding='ascii',newline='') as f:
            out=csv.writer(f,lineterminator='\n')
            out.writerow(columns);f.flush()
            doc=dict(step_ns=step,duration=duration,utc_origin_ns=w,reader_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
            (target/'method.json').write_text(json.dumps(doc,separators=(',',':')),encoding='ascii')
            i=0
            while i<=duration:
                due=t+i*step
                left=due-time.perf_counter_ns()
                if left>0:time.sleep(left/1e9)
                a,b,cend,e,*rest=get()
                if not i:e0=e
                need(e>=e0 and a<=b<=cend,'timing or driver reset')
                out.writerow([i,a,b,cend,e-e0,*rest]);f.flush();actual+=1
                if not i:print('NVML observations started',duration,'seconds',rest[:2],flush=True)
                if i==duration:break
                # Do not backfill missed slots with rapid duplicate reads.
                i=min(duration,max(i+1,(time.perf_counter_ns()-t)//step+1))
    print('NVML released',actual,'samples',round((cend/1e9),3),'s',flush=True)
if __name__=='__main__' and sys.argv[1:]!=['--probe']:
    need(len(sys.argv)==3,'observe.py --probe | LOCAL_FOLDER SECONDS')
    record(Path(sys.argv[1]),int(sys.argv[2]))
