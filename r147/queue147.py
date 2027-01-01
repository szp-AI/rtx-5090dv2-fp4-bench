"""R124 submission with a different body sentinel. No other CUDA command changes."""
from pathlib import Path
import sys,inspect
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base147 import marker,r,need
from queue124 import copies,rotor,Addr,Ptr,I,B,PAD,D
class Device(r.queue.Device):
    def launch(self,s,host):
        need(host is False,'deferred')
        q=self.prefix
        if q is not None:
            i,page=q.reserve(s)
            need(i==self.groups and page is q.storage[i%D],'queue index')
            steps=self.plans[rotor.coordinates(q.fold,i)]
        else:
            need(not s.pending,'pending')
            steps=((),)*len(s.program)
        cu=self.cu;up=self.up;core=self.main
        a,b,k,z,_,_=s.events
        cu('cuEventRecord',a,up)
        cu('cuMemsetD8Async',s.src,s.token,Addr(I+2*PAD),up)
        cu('cuMemcpyHtoDAsync_v2',s.args[0],Ptr(s.a),Addr(I),up)
        cu('cuMemsetD8Async',s.dst,s.token,Addr(B+2*PAD),up)
        cu('cuMemsetD8Async',Addr(s.dst.value+PAD),marker.TOKEN,Addr(B),up)
        cu('cuEventRecord',b,up)
        cu('cuStreamWaitEvent',core,b,0)
        cu('cuEventRecord',k,core)
        n=copies.submit(cu,self.fn,self.v['grid'],self.v['threads'],core,s.program,steps)
        cu('cuEventRecord',z,core)
        if q is not None:q.queued(i,n)
        else:need(n==0,'unscheduled copies')
        self.launches+=len(s.program);self.groups+=1
        s.pending=True
def verify():
    before=inspect.getsource(r.queue.Device.launch)
    after=inspect.getsource(Device.launch)
    need(before.count('0x70')==1 and before.replace('0x70','marker.TOKEN')==after and marker.TOKEN==123,
         'only the initial body byte may change')
    need(Device.download is r.queue.Device.download and Device.wait is r.queue.Device.wait
         and Device.__init__ is r.queue.Device.__init__,'unchanged queue')
    return len(before)
