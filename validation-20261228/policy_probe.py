"""Read-only check for clock-limiting counters. Never start or control a workload.

Only query outside of any exclusive experiment. The older violation API, when
present, aliases the field counters. It is not an independent sensor. Counter
units come from NVIDIA nvml.h and the nvmlViolationTime_t reference.
"""
from pathlib import Path
import os,sys,ctypes as c,json,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from nvml_observe import I,U,P,W,Field,need,ref,device
class Violation(c.Structure):
    _fields_=[('referenceTime',W),('violationTime',W)]
POLICIES=('sw_power','sw_thermal')
def unpack(field,expected):
    need(field.fieldId==expected and field.scopeId==0,'field identity')
    result={'rc':int(field.nvmlReturn)}
    if field.nvmlReturn:return result
    kind=field.valueType
    result['kind']=kind
    # These counters may readily exceed 32 bits. Refuse narrow values.
    if kind==3:result['ns']=field.value.ull
    elif kind==4 and 0<=field.value.ull<1<<63:result['ns']=field.value.ull
    else:result['unsupported_type']=True
    if 'ns' in result:result['us']=int(field.timestamp)
    return result
def attach():
    need(sys.platform=='win32' and c.sizeof(P)==8 and c.sizeof(Violation)==16,'ABI')
    # Call only while nvml_observe.device has an open single-device session.
    lib=c.WinDLL(str(Path(os.environ['WINDIR'])/'System32'/'nvml.dll'),winmode=0x800|0x100)
    def fn(name,*types):
        f=getattr(lib,'nvmlDeviceGet'+name);f.argtypes=list(types);f.restype=I
        return f
    handle=P()
    need(fn('HandleByIndex_v2',U,c.POINTER(P))(0,ref(handle))==0,'handle')
    read=fn('FieldValues',P,I,c.POINTER(Field))
    try:old=fn('ViolationStatus',P,I,c.POINTER(Violation))
    except AttributeError:old=None
    def get():
        x=(Field*2)()
        for i,v in enumerate(x):v.fieldId=i+74
        t0=time.perf_counter_ns()
        rc=read(handle,2,x)
        rows={}
        for i,role in enumerate(POLICIES):
            rows[role+'_field']=dict(rc=rc) if rc else unpack(x[i],i+74)
            value=Violation()
            rc2=None if old is None else old(handle,i,ref(value))
            rows[role+'_legacy']=dict(rc=rc2)
            if rc2==0:rows[role+'_legacy'].update(us=value.referenceTime,ns=value.violationTime)
        return t0,time.perf_counter_ns(),rows
    return get
def compare(first,last):
    start,a,one=first;b,end,two=last
    need(0<=start<=a<b<=end and one.keys()==two.keys(),'counter bracket')
    out={}
    for k,x in one.items():
        y=two[k]
        q=dict(status=[x['rc'],y['rc']])
        if 'kind' in x or 'kind' in y:q['types']=[x.get('kind'),y.get('kind')]
        if not ('ns' in x and 'ns' in y):
            q.update(state='unavailable')
        else:
            elapsed=(y['us']-x['us'])*1000;d=y['ns']-x['ns']
            # No assumed zero if the timestamp is missing, stale or reset.
            if x['us']<=0 or elapsed<=0 or d<0 or d>elapsed+1000:
                q.update(state='inconsistent')
            elif not b-a-1_000_000<=elapsed<=end-start+1_000_000:
                q.update(state='out-of-bracket')
            else:q.update(state='readable',reference_ns=elapsed,counter_ns=d)
        out[k]=q
    return dict(host_ns=[b-a,end-start],results=out)
def probe():
    with device() as (_,_,get):
        policy=attach()
        pre=get()
        first=policy()
        time.sleep(1.125)
        last=policy()
        post=get()
        need(pre[4:6]==post[4:6]==[400000,400000],'400 W setting')
        return dict(schema='policy-capability/1',power_mW=pre[4:6],**compare(first,last))
if __name__=='__main__':
    need(sys.argv[1:]==['--probe'],'explicit --probe only')
    print(json.dumps(probe(),allow_nan=False,sort_keys=True))

