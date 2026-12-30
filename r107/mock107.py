"""CPU-only call trace. No function pointers are called and no external DLL is loaded."""
from pathlib import Path
from types import SimpleNamespace as Box
import ctypes as c,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fresh107 import need,enc
import driver107 as drv,route107 as r
def rejected(fn):
    try:fn()
    except (KeyError,ValueError,AttributeError,TypeError):return 1
    raise RuntimeError('mutation was accepted')
def run(program,index):
    drv.validate(program)
    ev=list(range(200,206))
    base=(index+5)<<34
    src=base;dst=src+2**26
    a,items=drv.pack(src,dst,program)
    slot=Box(events=ev,src=drv.Addr(src),dst=drv.Addr(dst),args=a,program=items,token=0x69,pending=False,
           result=Box(ctypes=Box(data=base+2**27)),back=Box(ctypes=Box(data=base+2**28)),a=base+2**29)
    calls=[]
    def call(name,*v):
        calls.append((name,tuple(t.value if isinstance(t,(drv.Addr,drv.Ptr)) else t for t in v)))
    mock=Box(cu=call,fn=20,up=30,main=40,down=50,v=program,launches=0,groups=0)
    tests=rejected(lambda:drv.Driver.launch(mock,slot,True))+rejected(lambda:drv.Driver.download(mock,slot))
    drv.Driver.launch(mock,slot,False)
    tests+=rejected(lambda:drv.Driver.launch(mock,slot,False))
    need(slot.pending is True and mock.launches==len(program['args']) and mock.groups==1,'flight')
    drv.Driver.download(mock,slot)
    tests+=rejected(lambda:drv.Driver.download(mock,slot))
    need(not slot.pending,'readback')
    def expect(name,*v):need(calls.pop(0)==(name,v),'wrong '+name)
    expect('cuEventRecord',200,30)
    expect('cuMemsetD8Async',src,0x69,12552120+32768,30)
    expect('cuMemcpyHtoDAsync_v2',src+16384,slot.a,12552120,30)
    expect('cuMemsetD8Async',dst,0x69,16711680+32768,30)
    expect('cuEventRecord',201,30)
    expect('cuStreamWaitEvent',40,201,0)
    expect('cuEventRecord',202,40)
    for (values,argv),args in zip(items,program['args'],strict=True):
        expect('cuLaunchKernel',20,program['grid'],1,1,program['threads'],1,1,0,40,argv,None)
        need(list(argv)==[c.addressof(v) for v in values],'pointers')
        need([c.sizeof(t) for t in values]==[8,8,8]+[4]*len(args),'word lengths')
        need([v.value for v in values]==[src+16384,src+16384+12533760,dst+16384]+args,'arguments')
    expect('cuEventRecord',203,40)
    expect('cuStreamWaitEvent',50,203,0)
    expect('cuEventRecord',204,50)
    expect('cuMemcpyDtoHAsync_v2',slot.result.ctypes.data,dst,16711680+32768,50)
    expect('cuMemcpyDtoHAsync_v2',slot.back.ctypes.data,src,12552120+32768,50)
    expect('cuEventRecord',205,50)
    need(not calls,'no extra instructions')
    for k,v in [('image','0'*64),('grid',1),('threads',32),('reg',0),('args',[[0]]),('issued',1),
        ('ops',0),('words',0),('module','q0'),('tag','q0'),('study',1),('study_plan','old')]:
        tests+=rejected(lambda:drv.validate(dict(program,**{k:v})))
    return mock.launches,tests
if __name__=='__main__':
    programs=r.supported()
    full=[run(v,i) for i,v in enumerate(programs)]
    print('CPU mocks',len(full),'calls and negative checks',*[sum(t) for t in zip(*full)])
