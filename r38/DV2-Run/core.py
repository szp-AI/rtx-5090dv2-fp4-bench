# Extracted from the local matched harness and the pinned K780 experiment at ee8d64c (ISC).
import argparse,ctypes as c,hashlib,json,os,random,time,sys,subprocess,gzip
from pathlib import Path
from contextlib import ExitStack
INPUT={
 'upstream.cubin':'c8b39af0e3feb0ffaa009b62f6218f660de8267e3cbbb4a6d2acfd7ba5727ec5',
 'int8.cubin':'e31f7ae15757ae8278f8f40db8985e1f7e58a25f681c3a57bfeabf7cd0237e77',
 'fp4.cubin':'f85e34e7ee410dea2de26df6122b3af1b6ee62164cd2628521cce5608ec76d11',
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


def health():
    exe=str(SYS/'nvidia-smi.exe')
    rows=subprocess.check_output([exe,'--query-gpu=name,pci.device_id,driver_version,power.limit,driver_model.current',
                                   '--format=csv,noheader,nounits'],text=True,timeout=8).strip().splitlines()
    need(len(rows)==1,'single GPU')
    name,pci,driver,limit,model=map(str.strip,rows[0].split(','))
    allowed={'NVIDIA GeForce RTX 5090 D v2':0x2B8C10DE,'NVIDIA GeForce RTX 5090':0x2B8510DE}
    need(name in allowed and int(pci,16)==allowed[name] and float(limit)==400 and model=='WDDM','setup mismatch')
    return dict(name=name,pci=pci,driver=driver,limit=float(limit),model=model)
ROOT=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
INPUT.update({'watch16.cubin':'762fe97bb54399443d6fa101e88fbff577a4044d1c0e3d28d6d3610ff509d4fe','prefix.cubin':'2946f06ed82ac29b96271a65cdeb749814fdbb638d29e91b0119f68891e34972'})
