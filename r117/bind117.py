"""Single-GPU acquisition checks. Identifiers and the verification key never enter the public record."""
from pathlib import Path
from contextlib import contextmanager
import os,sys,ctypes as c,uuid,re,hmac,secrets,json,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r115').is_dir() else HERE.parent/'release'
MODEL='NVIDIA GeForce RTX 5090 D v2'
P=c.c_void_p
U=c.c_uint32
R=c.byref
def require(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(d):return json.dumps(d,allow_nan=False,sort_keys=True,separators=(',',':')).encode('ascii')
def lib(name):
    require(sys.platform=='win32' and c.sizeof(P)==8 and sys.byteorder=='little','Windows 64 bit')
    return c.WinDLL(str(Path(os.environ['SystemRoot'])/'System32'/(name+'.dll')),use_last_error=True)
class Desc(c.Structure):
    _fields_=[('name',c.c_wchar*128),('vendor',U),('product',U),('subsystem',U),('revision',U),
      ('dedicated',c.c_size_t),('system',c.c_size_t),('shared',c.c_size_t),('lo',U),('hi',U),('flags',U)]
def call(instance,idx,*types):
    require(instance.value and idx in (2,10,12,13),'COM slot')
    p=c.cast(instance,c.POINTER(c.POINTER(P)))[0][idx]
    require(p,'COM method')
    return c.WINFUNCTYPE(U,P,*types)(p)
def inventory():
    dll=lib('dxgi')
    require(c.sizeof(Desc)==312 and Desc.lo.offset==296 and Desc.flags.offset==304,'DXGI layout')
    iid=uuid.UUID('770aae78-f26f-4dba-a829-253c83d1b387').bytes_le
    factory=P()
    create=dll.CreateDXGIFactory1
    create.argtypes=(c.c_void_p,c.POINTER(P));create.restype=U
    key=(c.c_ubyte*16).from_buffer_copy(iid)
    require(create(key,R(factory))==0 and factory.value,'DXGI factory')
    devices={}
    try:
        fetch=call(factory,12,U,c.POINTER(P))
        for i in range(64):
            ptr=P()
            rc=fetch(factory,i,R(ptr))
            if rc==0x887a0002:break
            require(rc==0 and ptr.value,'adapter')
            try:
                d=Desc()
                require(call(ptr,10,c.POINTER(Desc))(ptr,R(d))==0,'description')
                luid=d.lo|(d.hi<<32)
                require(luid and luid not in devices,'unique adapters')
                devices[luid]=(d.vendor,d.product,d.flags,str(d.name))
            finally:call(ptr,2)(ptr)
        else:raise ValueError('adapter count')
        require(call(factory,13)(factory)==1,'adapter inventory changed')
    finally:call(factory,2)(factory)
    return devices
def select(dll,adapters):
    from adapter117 import select as choose
    return choose(dll,adapters)
def management(dll,handle=None):
    count=U()
    require(dll.nvmlDeviceGetCount_v2(R(count))==0 and count.value==1,'NVML inventory')
    if handle is None:
        handle=P()
        require(dll.nvmlDeviceGetHandleByIndex_v2(0,R(handle))==0 and handle.value,'NVML device')
    name=c.create_string_buffer(128);item=c.create_string_buffer(96)
    require(dll.nvmlDeviceGetName(handle,name,U(len(name)))==0 and
        name.value.decode('ascii').casefold()==MODEL.casefold(),'model')
    require(dll.nvmlDeviceGetUUID(handle,item,U(len(item)))==0 and
        re.fullmatch(rb'GPU-[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}',item.value),'NVML identity')
    raw=uuid.UUID(item.value[4:].decode('ascii')).bytes
    require(len(raw)==16 and any(raw),'nonzero identity')
    return raw
@contextmanager
def nvml():
    dll=lib('nvml')
    require(dll.nvmlInit_v2()==0,'NVML start')
    try:yield dll
    finally:require(dll.nvmlShutdown()==0,'NVML stop')
def cuda_existing():
    # No context creation or initialization here. Only use inside a measured worker after device.card.
    dll=lib('nvcuda')
    dev=c.c_int(-1);count=c.c_int()
    require(dll.cuCtxGetDevice(R(dev))==0 and dev.value==0 and
         dll.cuDeviceGetCount(R(count))==0 and count.value==1,'current device')
    a=c.create_string_buffer(16);b=c.create_string_buffer(16);luid=c.create_string_buffer(8);mask=U()
    require(dll.cuDeviceGetUuid_v2(a,dev)==0 and dll.cuDeviceGetUuid(b,dev)==0 and
        a.raw==b.raw and any(a.raw),'CUDA identity')
    require(dll.cuDeviceGetLuid(luid,R(mask),dev)==0,'CUDA adapter')
    return a.raw,int.from_bytes(luid.raw,'little'),mask.value
def match(expected,key,target,other):
    dev,luid,mask=other
    require(type(dev) is bytes and len(dev)==16 and hmac.compare_digest(expected,signature(key,dev)) and
            type(luid) is int and luid==target and type(mask) is int and mask==1,'identity, adapter or node')
class Blob(c.Structure):
    _fields_=[('size',U),('data',P)]
def protect(buf,opening):
    cp=lib('crypt32');k=lib('kernel32')
    buf=c.create_string_buffer(buf,len(buf))
    src=Blob(len(buf),c.addressof(buf));dst=Blob()
    fn=cp.CryptUnprotectData if opening else cp.CryptProtectData
    fn.argtypes=(c.POINTER(Blob),P,P,P,P,U,c.POINTER(Blob));fn.restype=c.c_int
    require(fn(R(src),None,None,None,None,1,R(dst))==1,'local protected binding')
    try:
        require(0<dst.size<=4096 and dst.data,'protected length')
        return c.string_at(dst.data,dst.size)
    finally:
        k.LocalFree.argtypes=[P];k.LocalFree.restype=P
        require(not k.LocalFree(dst.data),'local release')
def signature(key,raw):
    require(len(key)==32 and len(raw)==16,'binding shape')
    return hmac.digest(key,b'FP4 single board v1\x00'+raw,'sha256')
def fresh(path):
    path=Path(path)
    require(path.is_absolute() and path.parent.is_dir() and not path.exists() and path.name.endswith('.dpapi'),'fresh local path')
    with nvml() as dll:
        raw=management(dll)
        select(dll,inventory())
    k=secrets.token_bytes(32);record=k+signature(k,raw)
    sealed=protect(record,False)
    require(hmac.compare_digest(record,protect(sealed,True)),'local binding readback')
    with path.open('xb') as f:f.write(sealed)
def read(path):
    path=Path(path)
    require(path.is_file() and not path.is_symlink() and path.name.endswith('.dpapi') and 0<path.stat().st_size<=4096,'binding file')
    clear=protect(path.read_bytes(),True)
    require(len(clear)==64,'local binding size')
    return clear[:32],clear[32:]
class Scope:
    def __init__(self,path):
        self._key,self._expected=read(path)
        self.adapters=inventory()
        self.passes=0;self.management_checks=0
        with nvml() as dll:
            self.check(dll)
            self.target=select(dll,self.adapters)
    def check(self,dll,handle=None):
        raw=management(dll,handle)
        require(hmac.compare_digest(self._expected,signature(self._key,raw)),'different board')
        self.management_checks+=1
    def current(self,watch):
        self.check(watch.dll,watch.h)
        match(self._expected,self._key,self.target,cuda_existing())
        self.passes+=1
    def final(self):
        require(self.adapters==inventory(),'adapter set changed')
        with nvml() as dll:
            self.check(dll)
            require(select(dll,self.adapters)==self.target,'adapter location changed')
    def stamp(self,message):
        return hmac.digest(self._key,b'FP4 local record v1\x00'+self._expected+message,'sha256')
if __name__=='__main__':
    require(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==3 and sys.argv[1] in ('--enrol','--passive'),'local mode')
    sys.path.insert(0,str(HERE))
    sys.modules['bind117']=sys.modules[__name__]
    path=Path(sys.argv[2]).resolve()
    if sys.argv[1]=='--enrol':fresh(path)
    s=Scope(path)
    with nvml() as dll:s.check(dll)
    s.final()
    print('One matching NVIDIA adapter, protected local binding',len(s.adapters),'DXGI entries. No CUDA call.')
