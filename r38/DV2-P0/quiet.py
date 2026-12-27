"""Read-only Windows readiness checks. This module never opens a CUDA context.
Only booleans and aggregate device readings leave the probe. WDDM desktop
contexts may be listed as compute clients by the NVIDIA management interface.
"""
import ctypes as c,hashlib,math,os,re,sys,time,subprocess
from contextlib import ExitStack
from pathlib import Path
D=Path(__file__).resolve().parent
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt','isolated Windows Python required')
cp=D.parent/'DV2-Run'/'core.py'
need(hashlib.sha256(cp.read_bytes()).hexdigest()=='080f27eb73a876fb840a37dcc0f0882ceab719e80ef2bc63d5bae5838a56eb90','telemetry helper')
sys.path.insert(0,str(cp.parent))
from core import health,meter,SYS,J,U,P,I,ref,check
class Proc(c.Structure):
    _fields_=[('size',J),('usage',J),('pid',J),('heap',U),('mid',J),('threads',J),('parent',J),('priority',I),('flags',J),('exe',c.c_wchar*260)]
class Last(c.Structure):
    _fields_=[('size',J),('ticks',J)]
class PDHVal(c.Structure):
    _fields_=[('status',J),('v',c.c_double)]
class Item(c.Structure):
    _fields_=[('name',c.c_wchar_p),('val',PDHVal)]
K=c.WinDLL(str(SYS/'kernel32.dll'),use_last_error=True)
K.CreateToolhelp32Snapshot.restype=P
K.GetTickCount.restype=J
K.CreateMutexW.restype=P
GUI=c.WinDLL(str(SYS/'user32.dll'))
def competing():
    snap=K.CreateToolhelp32Snapshot(2,0)
    need(snap not in (P(-1).value,None),'no task data')
    try:
        p=Proc();p.size=c.sizeof(p)
        ok=K.Process32FirstW(P(snap),ref(p))
        need(ok,'process enumeration')
        while ok:
            n=p.exe.lower()
            if p.pid!=os.getpid() and (any(s in n for s in ('miner','ncu.exe','nsys','llama','nvcc','furmark','occt','comfyui','ollama','kombustor','unigine','gpustress'))
                or n.startswith(('python','t-rex','rigel','hashcat','bpm.exe','cuda','blender','torch','benchmark','3dmark'))):
                return True
            ok=K.Process32NextW(P(snap),ref(p))
        need(c.get_last_error()==18,'partial process enumeration')
        return False
    finally:K.CloseHandle(P(snap))
def untouched():
    p=Last(c.sizeof(Last),0)
    need(GUI.GetLastInputInfo(ref(p)),'idle status unavailable')
    return ((K.GetTickCount()-p.ticks)&0xffffffff)>60000
def no_compute():
    # Reject pure compute contexts. All remaining engines, including mixed graphics and
    # compute contexts, must separately pass activity, power and interaction checks.
    x=subprocess.run([str(SYS/'nvidia-smi.exe')],check=True,timeout=6,capture_output=True).stdout.decode('ascii','replace')
    need('Processes:' in x and ('PID' in x or 'No running processes' in x),'process table unavailable')
    for line in x.split('Processes:',1)[1].splitlines():
        m=re.search(r'^\|\s+\d+\s+(?:N/A|\d+)\s+(?:N/A|\d+)\s+(\d+)\s+(\S+)\s+',line)
        if m and int(m[1])!=os.getpid() and m[2] not in ('C+G','G'):return False
    return True
def exclusive(es):
    c.set_last_error(0)
    mutex=K.CreateMutexW(None,0,'Local\\DV2_P0_quiet_20261225')
    err=c.get_last_error()
    need(mutex,'local trial mutex')
    es.callback(K.CloseHandle,P(mutex))
    need(err!=183,'trial already active')
def engines(es):
    # PDH counters are sampled by process and engine. Do not retain names or identifiers.
    pdh=c.WinDLL(str(SYS/'pdh.dll'))
    q=P();counter=P()
    need(pdh.PdhOpenQueryW(None,U(0),ref(q))==0,'engine query unavailable')
    es.callback(pdh.PdhCloseQuery,q)
    path=r'\GPU Engine(*)\Utilization Percentage'
    need(pdh.PdhAddEnglishCounterW(q,path,U(0),ref(counter))==0,'engine counter unavailable')
    need(pdh.PdhCollectQueryData(q)==0,'engine counter sample')
    def sample():
        need(pdh.PdhCollectQueryData(q)==0,'engine counter')
        length,n=J(),J()
        fmt=0x200|0x8000
        rc=pdh.PdhGetFormattedCounterArrayW(counter,fmt,ref(length),ref(n),None)
        need((rc&0xffffffff)==0x800007d2 and 0<length.value<16*1024*1024,'engine counter size')
        length.value+=4096
        buf=c.create_string_buffer(length.value)
        need(pdh.PdhGetFormattedCounterArrayW(counter,fmt,ref(length),ref(n),buf)==0 and 0<n.value<=len(buf)//c.sizeof(Item),'engine counter array')
        data=c.cast(buf,c.POINTER(Item));load=work=0.;valid=0
        for j in range(n.value):
            r=data[j]
            name=r.name.lower()
            m=re.match(r'pid_(\d+)_',name)
            need(m,'engine name')
            if int(m[1])==os.getpid():continue
            need(r.val.status in (0,1) and math.isfinite(r.val.v) and r.val.v>=0,'invalid engine row')
            valid+=1
            load+=r.val.v
            if 'compute' in name or 'cuda' in name:work+=r.val.v
        need(valid>0,'no external engine coverage')
        return load,work
    return sample
def ok(z):
    return z['limit']==400 and z['util']<=2 and z['W']<90 and z['C']<60
class Watch:
    def __init__(self,es):
        exclusive(es)
        need(not competing() and untouched(),'busy')
        self.card=health()
        need(self.card['name']=='NVIDIA GeForce RTX 5090 D v2' and self.card['driver']=='595.79','device mismatch')
        need(no_compute(),'another compute context')
        self.read=meter(es); self.activity=engines(es)
        for _ in range(12):
            time.sleep(1)
            need(ok(self.read()),'GPU not idle')
            self.guard(force=True)
        need(no_compute(),'new compute context')
    def guard(self,force=False):
        t=time.monotonic()
        need(untouched(),'desktop in use')
        if not force and t-getattr(self,'last',0)<.14:return None
        need(not competing(),'another process')
        busy,compute=self.activity()
        need(busy<=2. and compute<=.01,'other GPU activity')
        v=self.read()
        need(v['C']<65 and v['limit']==400,'temperature or limit')
        self.last=t
        return v
def diagnostics():
    # Never triggers a trial. A blocked result here is expected when a miner is running.
    with ExitStack() as es:
        a=engines(es)
        time.sleep(1)
        total,compute=a()
        print('read-only checks',dict(other_job=competing(),desktop_quiet=untouched(),engine_quiet=total<=2. and compute<=.01,
            nvml_quiet=ok(meter(es)()),no_pure_compute=no_compute()))
if __name__=='__main__':
    if sys.argv[1:]==['--observe']:diagnostics()
    elif sys.argv[1:]==['--idle']:
        with ExitStack() as stack:Watch(stack)
        print('Idle screen passed. No CUDA work was started.')
    else:print('No system checks unless --observe or --idle.')

