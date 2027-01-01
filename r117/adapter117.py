"""Resolve one local physical device by PCI location, WDDM adapter handle and DXGI identifier."""
import ctypes as c,re
from bind117 import U,P,R,lib,require,MODEL
class Address(c.Structure):
    _fields_=[('legacy',c.c_char*16),('domain',U),('bus',U),('slot',U),('model',U),
              ('sub',U),('bus_id',c.c_char*32)]
class Link(c.Structure):
    _fields_=[('low',U),('high',U),('adapter',U)]
class Query(c.Structure):
    _fields_=[('adapter',U),('kind',U),('payload',P),('size',U)]
def pci(dll):
    device=P();address=Address()
    require(dll.nvmlDeviceGetHandleByIndex_v2(0,R(device))==0 and device.value,'handle')
    require(dll.nvmlDeviceGetPciInfo_v3(device,R(address))==0,'management location')
    fields=re.fullmatch(rb'([0-9a-fA-F]{8}):([0-9a-fA-F]{2}):([0-9a-fA-F]{2})\.([0-7])',address.bus_id)
    require(fields is not None,'management address')
    domain,bus,slot,fn=(int(k,16) for k in fields.groups())
    require(domain==address.domain==0 and bus==address.bus and slot==address.slot and
        (address.model&0xffff)==0x10de,'address fields')
    return (bus,slot,fn,address.model&65535,address.model>>16)
def windows(luid):
    dll=lib('gdi32')
    opened=Link(luid&0xffffffff,luid>>32,0)
    require(dll.D3DKMTOpenAdapterFromLuid(R(opened))==0 and opened.adapter,'WDDM open')
    def ask(t,n):
        payload=(U*n)()
        desc=Query(opened.adapter,t,c.addressof(payload),c.sizeof(payload))
        require(dll.D3DKMTQueryAdapterInfo(R(desc))==0,'WDDM location query')
        return tuple(payload)
    try:
        k,=ask(30,1)
        index,vendor,product,_,_,_,_=ask(31,7)
        require(k>=1 and index==0,'physical indices')
        coord=ask(6,3) if vendor==0x10de else (None,None,None)
        return (k,coord+(vendor,product))
    finally:
        arg=U(opened.adapter)
        require(dll.D3DKMTCloseAdapter(R(arg))==0,'WDDM close')
def choose(point,adapters,mapping):
    found=[k for k,info in mapping.items() if info[1]==point]
    require(len(found)==1 and mapping[found[0]][0]==1,'one matching physical location')
    key=found[0];vendor,device,flags,name=adapters[key]
    require((vendor,device)==point[3:] and not flags&2 and name.casefold()==MODEL.casefold(),'WDDM and DXGI')
    return key
def select(dll,adapters):
    keys=[k for k,(vendor,device,flags,name) in adapters.items() if vendor==0x10de and not flags&2]
    require(keys,'NVIDIA adapter')
    point=pci(dll)
    matches={k:windows(k) for k in keys}
    return choose(point,adapters,matches)
