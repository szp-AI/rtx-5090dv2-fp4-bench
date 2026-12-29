"""One unchanged q0 image. Split the timing of preparation, kernel and readback."""
from pathlib import Path
import sys,ctypes as c
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scheme70 import B,I,D,W,PAD,SKIP,need,ARGS
Ptr,Addr,UInt,Int,Float=c.c_void_p,c.c_size_t,c.c_uint,c.c_int,c.c_float
ref=c.byref

class Slot:
    def __init__(self,make):
        import numpy as np
        self.packet=make(I+2*PAD)
        self.data=self.packet[PAD:-PAD]
        self.back=make(I+2*PAD)
        self.result=make(B+2*PAD)
        self.echo=self.back[PAD:-PAD]
        self.test=self.result[PAD:-PAD].view('<u4')
        self.ref=np.empty(W,'<u4')
        self.a,self.b,self.r=[v.ctypes.data for v in (self.data,self.test,self.ref)]
        self.hashes=[memoryview(v).cast('B').toreadonly() for v in (self.echo,self.ref,self.test)]
        need([len(x) for x in self.hashes]==[I,B,B] and self.a%16==self.b%16==self.r%16==0,'layout')
        self.pending=False
    def prepare(self,i):
        need(not self.pending,'reuse')
        self.token=0x96 if (i//D)%2==0 else 0x69
        for a,b in [(self.packet,self.token),(self.back,0x5e),(self.result,0x5e)]:
            a[:PAD].fill(b);a[-PAD:].fill(b)
    def compare(self):
        import numpy as np
        for x in (self.back,self.result,self.packet):
            need(np.all(x[:PAD]==self.token) and np.all(x[-PAD:]==self.token),'pad')
        need(np.array_equal(self.data,self.echo),'device input')
class Host:
    def __init__(self,eng):
        import numpy as np
        self.slots=[Slot(lambda n:np.empty(n,'u1')) for _ in range(D)]
        self.eng=eng
    def launch(self,s,host):
        need(not s.pending,'pending')
        self.eng.emulate(s)
        s.result[:PAD].fill(s.token);s.result[-PAD:].fill(s.token)
        s.back[:]=s.packet
        s.pending=True
    def download(self,s):
        need(s.pending,'download')
        s.pending=False
    def wait(self,s):
        need(not s.pending,'drain')
        return [0]*6
    def sync(self):pass

class Driver:
    def __init__(self,es,watch,arm,code):
        import device,numpy as np
        need(arm['image']==ARGS['q0'],'program identity')
        self.cu,self.main,_,_,fn,caps,allocate=device.card(es,{'q0':arm},{'q0':code},watch.q.SYS)
        cu=self.cu;self.fn=fn['q0']
        need(caps=={'q0':3},'residency')
        self.up=Ptr();self.down=Ptr()
        for st in (self.up,self.down):
            cu('cuStreamCreate',ref(st),1);es.callback(cu,'cuStreamDestroy_v2',st)
        def page(n):
            p=Ptr()
            cu('cuMemAllocHost_v2',ref(p),Addr(n));es.callback(cu,'cuMemFreeHost',p)
            return np.ctypeslib.as_array((c.c_uint8*n).from_address(p.value))
        self.blit={}
        for token in (0x96,0x69):
            a=page(B+2*PAD);a.fill(token);a.flags.writeable=False
            self.blit[token]=a
        self.slots=[]
        for k in range(D):
            s=Slot(page)
            s.src=allocate(I+2*PAD);s.dst=allocate(B+2*PAD)
            s.args=[Addr(s.src.value+PAD),Addr(s.src.value+PAD+SKIP),Addr(s.dst.value+PAD),UInt(32768)]
            s.vector=(Ptr*4)(*(c.addressof(x) for x in s.args))
            s.events=[Ptr() for _ in range(6)]
            for j,x in enumerate(s.events):
                cu('cuEventCreate',ref(x),int(j==5));es.callback(cu,'cuEventDestroy_v2',x)
            self.slots.append(s)
        free=Addr();total=Addr()
        cu('cuMemGetInfo_v2',ref(free),ref(total))
        need(free.value>=4*2**30,'reserve')
        es.callback(self.sync)
    def launch(self,s,host):
        cu=self.cu;up=self.up;core=self.main
        a,b,k,z,r,x=s.events
        need(not s.pending,'active')
        cu('cuEventRecord',a,up)
        if host:
            cu('cuMemcpyHtoDAsync_v2',s.src,Ptr(s.packet.ctypes.data),Addr(I+2*PAD),up)
            cu('cuMemcpyHtoDAsync_v2',s.dst,Ptr(self.blit[s.token].ctypes.data),Addr(B+2*PAD),up)
        else:
            cu('cuMemsetD8Async',s.src,s.token,Addr(I+2*PAD),up)
            cu('cuMemcpyHtoDAsync_v2',s.args[0],Ptr(s.a),Addr(I),up)
            cu('cuMemsetD8Async',s.dst,s.token,Addr(B+2*PAD),up)
        cu('cuEventRecord',b,up)
        cu('cuStreamWaitEvent',core,b,0)
        cu('cuEventRecord',k,core)
        cu('cuLaunchKernel',self.fn,510,1,1,128,1,1,0,core,s.vector,None)
        cu('cuEventRecord',z,core)
        s.pending=True
    def download(self,s):
        need(s.pending,'no producer')
        cu=self.cu;down=self.down
        a,b,k,z,r,x=s.events
        cu('cuStreamWaitEvent',down,z,0)
        cu('cuEventRecord',r,down)
        cu('cuMemcpyDtoHAsync_v2',Ptr(s.result.ctypes.data),s.dst,Addr(B+2*PAD),down)
        cu('cuMemcpyDtoHAsync_v2',Ptr(s.back.ctypes.data),s.src,Addr(I+2*PAD),down)
        cu('cuEventRecord',x,down)
        s.pending=False
    def wait(self,s):
        need(not s.pending,'transfer not queued')
        ev=s.events
        self.cu('cuEventSynchronize',ev[5])
        def elapsed(i,j):
            v=Float()
            self.cu('cuEventElapsedTime',ref(v),ev[i],ev[j])
            need(0<=v.value<1000,'elapsed')
            return round(v.value*1000000)
        return [elapsed(j,j+1) for j in range(5)]+[elapsed(0,5)]
    def sync(self):
        for st in (self.up,self.main,self.down):self.cu('cuStreamSynchronize',st)
