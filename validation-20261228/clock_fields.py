"""Only two clock readings on Kernel-General time events. Local numerical cross-check."""
import os,sys,json,ctypes as ct
from contextlib import ExitStack
from pathlib import Path
from datetime import datetime,timezone
U,H,W,I=ct.c_uint32,ct.c_void_p,ct.c_wchar_p,ct.c_int
ptr=ct.POINTER
TICKS=10_000_000
def require(x,key):
    if not x:raise ValueError(key)
def utc(x):return datetime.fromtimestamp(x,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
class Variant(ct.Structure):
    _fields_=[('file_ticks',ct.c_uint64),('count',U),('kind',U)]
def changes(first,last):
    require(sys.platform=='win32' and ct.sizeof(Variant)==16 and 0<last-first<14*86400,'interval')
    def load(name,ret,*args):
        f=getattr(lib,name);f.restype=ret;f.argtypes=args;return f
    lib=ct.WinDLL(str(Path(os.environ['WINDIR'])/'System32/wevtapi.dll'),use_last_error=True,winmode=0x900)
    create=load('EvtCreateRenderContext',H,U,ptr(W),U)
    render=load('EvtRender',I,H,H,U,U,H,ptr(U),ptr(U))
    query=load('EvtQuery',H,H,W,W,U)
    collect=load('EvtNext',I,H,U,ptr(H),U,U,ptr(U))
    close=load('EvtClose',I,H)
    def finish(handle):require(close(handle),'event cleanup')
    filter=("*[System[Provider[@Name='Microsoft-Windows-Kernel-General'] and EventID=1 and "
        "TimeCreated[@SystemTime>='"+utc(first)+"' and @SystemTime<='"+utc(last)+"']]]")
    cols=(W*2)("Event/EventData/Data[@Name='OldTime']","Event/EventData/Data[@Name='NewTime']")
    with ExitStack() as handles:
        selection=query(None,'System',filter,0x101)
        require(selection,'event filter');handles.callback(finish,selection)
        properties=create(2,cols,0)
        require(properties,'projection');handles.callback(finish,properties)
        sequence=[]
        event=H();n=U()
        while collect(selection,1,ct.byref(event),3000,0,ct.byref(n)):
            try:
                require(n.value==1 and event.value,'single event')
                used=U();count=U();vec=(Variant*2)()
                require(render(properties,event,0,ct.sizeof(vec),vec,ct.byref(used),ct.byref(count)),'clock values only')
                require(count.value==2 and used.value==32 and all(v.kind==17 for v in vec),'filetime representation')
                a,b=[v.file_ticks-(11644473600+first)*TICKS for v in vec]
                sequence.append(dict(old=a,new=b))
            finally:finish(event)
        require(ct.get_last_error()==259,'truncated sequence')
    return dict(unit=TICKS,duration=last-first,events=sequence)
if __name__=='__main__':
    require(sys.flags.isolated and len(sys.argv)==4,'first second, final second and reference input')
    data=changes(int(sys.argv[1]),int(sys.argv[2]))
    expected=json.loads(Path(sys.argv[3]).read_bytes())
    require(data==expected,'clock records differ')
    seq=data['events']
    print('Typed time changes agree',len(seq),'cumulative ms',sum(v['new']-v['old'] for v in seq)/10000)
