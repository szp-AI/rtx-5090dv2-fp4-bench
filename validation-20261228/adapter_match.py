"""Join a single NVML physical GPU to a single WDDM adapter without starting CUDA.
Keep PCI addresses and LUIDs in memory only. The CUDA check is separate.
"""
import sys,re,ctypes as ct
from pathlib import Path
from contextlib import ExitStack
sys.path.insert(0,str(Path(__file__).resolve().parent))
import card_scope as cs
from card_scope import require,U,I,P,fn,ref
class Pci(ct.Structure):
    _fields_=[('legacy',ct.c_char*16),('domain',U),('bus',U),('dev',U),('ids',U),('sub',U),('addr',ct.c_char*32)]
class Adapter(ct.Structure):
    _fields_=[('handle',U),('lo',U),('hi',U),('sources',U),('pref',I)]
class Enumeration(ct.Structure):
    _fields_=[('count',U),('items',ct.POINTER(Adapter))]
class Query(ct.Structure):
    _fields_=[('handle',U),('kind',I),('data',P),('size',U)]
def vendor_info():
    # Must be inside cs.physical(), which owns the NVML lifetime.
    lib=cs.load('nvml.dll')
    p=P();pci=Pci()
    fn(lib,'nvmlDeviceGetHandleByIndex_v2',U,ct.POINTER(P))(0,ref(p))
    require(p.value,'NVML handle')
    fn(lib,'nvmlDeviceGetPciInfo_v3',P,ct.POINTER(Pci))(p,ref(pci))
    fields=re.fullmatch(b'([a-fA-F0-9]{8}):([a-fA-F0-9]{2}):([a-fA-F0-9]{2})[.]([0-7])',pci.addr)
    require(fields and pci.domain==0 and pci.ids%65536==0x10de,'domain or vendor')
    d,b,x,f=[int(r,16) for r in fields.groups()]
    require((d,b,x)==(pci.domain,pci.bus,pci.dev) and x<=31,'PCI path')
    return (b,x,f,pci.ids%65536,pci.ids>>16)
def wddm():
    require([ct.sizeof(v) for v in (Pci,Adapter,Enumeration,Query)]==[68,20,16,24],'Windows x64')
    lib=cs.load('gdi32.dll')
    close=fn(lib,'D3DKMTCloseAdapter',ct.POINTER(U))
    get=fn(lib,'D3DKMTQueryAdapterInfo',ct.POINTER(Query))
    def request(handle,kind,count):
        data=(U*count)()
        req=Query(handle,kind,ct.cast(data,P),ct.sizeof(data))
        get(ref(req))
        return tuple(data)
    with ExitStack() as entries:
        pool=(Adapter*64)()
        arg=Enumeration(len(pool),pool)
        fn(lib,'D3DKMTEnumAdapters2',ct.POINTER(Enumeration))(ref(arg))
        # Close precisely the handles obtained by this enumeration on every path.
        for v in pool[:min(arg.count,len(pool))]:
            if v.handle:entries.callback(close,ref(U(v.handle)))
        require(0<arg.count<=len(pool),'WDDM adapters')
        result={}
        for v in pool[:arg.count]:
            luid=(v.hi<<32)+v.lo
            require(luid and luid not in result and v.handle,'unique WDDM adapters')
            count,=request(v.handle,30,1)
            require(count>0,'physical device count')
            # DEVICE_IDS begins with the selected physical index, here zero.
            index,ven,dev,subven,subsys,revision,kind=request(v.handle,31,7)
            require(index==0,'unexpected physical index')
            point=request(v.handle,6,3) if ven==0x10de else (None,None,None)
            result[luid]=(count,(*point,ven,dev))
        return result
def choose(target,rows):
    matches=[v for v,(_,record) in rows.items() if record==target]
    require(len(matches)==1 and rows[matches[0]][0]==1,'unambiguous single physical adapter')
    return matches[0]
def bind(local):
    key,tag=cs.read(local)
    with cs.physical() as read:
        cs.same(key,tag,read())
        target=vendor_info()
        found=wddm()
        luid=choose(target,found)
        require(vendor_info()==target,'device changed')
        cs.same(key,tag,read())
    return luid,frozenset(found)
def cross(local,pair):
    # Only inside a separate, already-authorized CUDA observation.
    uid,mask=cs.cuda_context(local)
    require((uid,mask)==(pair[0],1) and bind(local)==pair,'CUDA device does not match WDDM inventory')
    return True
if __name__=='__main__':
    require(len(sys.argv)==3 and sys.argv[1]=='--check','private anchor file')
    out=bind(Path(sys.argv[2]))
    require(out==bind(Path(sys.argv[2])),'unstable adapter list')
    print('One NVML to WDDM match, enumerations agree. No CUDA query.')
