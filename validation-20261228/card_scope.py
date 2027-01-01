"""Local device continuity for one Windows GPU. No raw identifiers are saved.
Install the anchor once per study. Never include it in archives or repositories.
The observation mode only inspects NVML. CUDA checks require a caller-owned context.
"""
from contextlib import contextmanager
from pathlib import Path
import ctypes as ct, hashlib,hmac,os,re,secrets,sys
U,P,I=ct.c_uint32,ct.c_void_p,ct.c_int
ref=ct.byref
MARK=b'card-check:v1\x00'
def require(x,msg):
    if not x:raise ValueError(msg)
def load(name):
    require(os.name=='nt' and ct.sizeof(P)==8,'Windows 64-bit')
    return ct.WinDLL(str(Path(os.environ['WINDIR'])/'System32'/name),winmode=0x100|0x800)
def fn(lib,name,*args):
    f=getattr(lib,name);f.argtypes=list(args);f.restype=I
    def call(*values):
        code=f(*values)
        if code:raise RuntimeError(name+' status '+str(code))
    return call
class Blob(ct.Structure):
    _fields_=[('size',U),('ptr',P)]
def vault(data,opening):
    """Windows DPAPI, user scope, no prompting. Persist only the protected blob."""
    require(type(data) is bytes and 0<len(data)<=65536 and type(opening) is bool,'record size')
    lib=load('crypt32.dll')
    op=getattr(lib,'CryptUnprotectData' if opening else 'CryptProtectData')
    op.restype=I;op.argtypes=[ct.POINTER(Blob),P,P,P,P,U,ct.POINTER(Blob)]
    free=load('kernel32.dll').LocalFree
    free.restype=P;free.argtypes=[P]
    buf=ct.create_string_buffer(data)
    inp=Blob(len(data),ct.cast(buf,P));out=Blob()
    try:
        require(op(ref(inp),None,None,None,None,1,ref(out))!=0,'DPAPI operation')
        require(out.ptr and 0<out.size<=65536,'DPAPI readback')
        return ct.string_at(out.ptr,out.size)
    finally:
        ct.memset(buf,0,len(buf))
        if out.ptr:
            ct.memset(out.ptr,0,out.size)
            require(not free(out.ptr),'DPAPI release')
def binary(v):
    require(type(v)is bytes and len(v)==16 and any(v),'device bytes')
    return v
def normal(txt):
    require(type(txt)is bytes and re.fullmatch(b'GPU-[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}',txt),
          'physical NVML device format')
    return binary(bytes.fromhex(txt[4:].replace(b'-',b'').decode('ascii')))
def private_code(key,device):
    require(type(key)is bytes and len(key)==32,'anchor')
    return hmac.digest(key,MARK+binary(device),'sha256')
def same(key,tag,value):
    require(type(tag)is bytes and len(tag)==32 and hmac.compare_digest(private_code(key,value),tag),
            'unexpected physical GPU')
def pair(key,tag,nv,cu):
    require(hmac.compare_digest(binary(nv),binary(cu)),'different NVML and CUDA devices')
    same(key,tag,nv)
def create(path,value):
    require(not path.is_symlink() and not path.exists(),'anchor exists')
    key=secrets.token_bytes(32)
    data=MARK+key+private_code(key,value)
    locked=vault(data,False)
    require(hmac.compare_digest(vault(locked,True),data),'local round trip')
    with path.open('xb') as out:out.write(locked)
    k,t=read(path)
    same(k,t,value)
def read(path):
    require(path.is_file() and not path.is_symlink() and 1<=path.stat().st_size<=65536,'local anchor')
    data=vault(path.read_bytes(),True)
    require(len(data)==len(MARK)+64 and data.startswith(MARK),'anchor record')
    return data[-64:-32],data[-32:]
@contextmanager
def physical():
    nv=load('nvml.dll')
    init=fn(nv,'nvmlInit_v2');end=fn(nv,'nvmlShutdown')
    number=fn(nv,'nvmlDeviceGetCount_v2',ct.POINTER(U))
    device=fn(nv,'nvmlDeviceGetHandleByIndex_v2',U,ct.POINTER(P))
    uid=fn(nv,'nvmlDeviceGetUUID',P,P,U)
    def value():
        n=U();number(ref(n));require(n.value==1,'single NVML device')
        p=P();device(0,ref(p));require(p.value,'NVML handle')
        x=ct.create_string_buffer(128)
        uid(p,x,len(x))
        return normal(x.value)
    init()
    try:yield value
    finally:end()
@contextmanager
def watch(path):
    key,tag=read(path)
    with physical() as nv:
        def check():same(key,tag,nv())
        check()
        try:yield check
        finally:check()
def cuda_context(path):
    """Call after creating the context and again before release. Does not create a context."""
    key,tag=read(path)
    cu=load('nvcuda.dll')
    n=I();dev=I(-1)
    fn(cu,'cuDeviceGetCount',ct.POINTER(I))(ref(n))
    require(n.value==1,'single CUDA device')
    fn(cu,'cuCtxGetDevice',ct.POINTER(I))(ref(dev))
    require(dev.value==0,'expected active CUDA ordinal')
    raw=(ct.c_ubyte*16)()
    fn(cu,'cuDeviceGetUuid_v2',P,I)(ref(raw),dev)
    with physical() as nv:pair(key,tag,nv(),bytes(raw))
    luid=(ct.c_ubyte*8)();mask=U()
    fn(cu,'cuDeviceGetLuid',P,ct.POINTER(U),I)(ref(luid),ref(mask),dev)
    require(any(luid) and mask.value>0,'Windows device link')
    return int.from_bytes(bytes(luid),'little'),mask.value
def seal(path,record,stage):
    """Private sidecar tied to a particular record and study. Does not attest data origin."""
    require(type(record) is bytes and record and type(stage)is bytes and 1<=len(stage)<=64,'sidecar input')
    key,tag=read(path)
    return hmac.digest(key,b'card-check:stage:v1\x00'+tag+bytes([len(stage)])+stage+hashlib.sha256(record).digest(),'sha256')
def confirm(path,record,stage,sidecar):
    require(type(sidecar)is bytes and hmac.compare_digest(seal(path,record,stage),sidecar),'foreign receipt')
def main():
    require(sys.flags.isolated and sys.dont_write_bytecode,'isolated interpreter')
    require(len(sys.argv)==3 and sys.argv[1] in ['--enroll','--verify'],'mode and local file')
    path=Path(sys.argv[2])
    if sys.argv[1]=='--enroll':
        with physical() as nv:create(path,nv())
    with watch(path) as check:check()
    print('Single NVML device matched local study. No CUDA check in this mode.')
if __name__=='__main__':main()
