"""R115 receiver with the R119 per-slot pointer plan and the same exclusive page lifetime."""
from pathlib import Path
from time import perf_counter_ns as clock
import ctypes as c,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents120 import g,rotor
from route115 import enc,need,checks,t,f
import driver107 as d,transfer70 as tr,return113 as copies
from driver107 import Ptr,Addr,ref,I,B,PAD
D=f.D
need(D==6 and PAD==t.PAD and B==t.B and f.FLIGHT==3,'fixed layout')
def marker(i):return (0x96,0x69)[(i//D)%2]
class Prefix:
    def __init__(self,slots,desc,check,page,origin):
        self.desc=desc
        need(enc(g.describe(desc['label']))==enc(desc) and len(slots)==D,'return policy')
        self.check=check
        self.slots=slots
        self.origin=origin
        self.fold=desc['fold']
        self.logs=[]
        self.open=[None]*D
        self.jobs=self.readers=0
        self.storage=[page(2*PAD+desc['bytes']) for i in range(D)]
        ends=[]
        for p in self.storage:
            checks.initialize(p,self.fold)
            need(checks.preamble(p),'initial fill')
            start=p.ctypes.data
            need(all(start>=b or start+p.nbytes<=a for a,b in ends),'separate pages')
            ends.append((start,start+p.nbytes))
    def reserve(self,slot):
        i=self.jobs;j=i%D
        need(slot is self.slots[j] and not slot.pending and self.open[j] is None and slot.token==marker(i),'reuse')
        self.open[j]=[i,None];self.jobs+=1
        return i,self.storage[j]
    def queued(self,i,n):
        j=i%D
        need(self.open[j]==[i,None] and n==self.desc['copies'],'transfer count')
        self.open[j][1]=n
    def consume(self,i):
        j=i%D;slot=self.slots[j]
        need(self.open[j]==[i,self.desc['copies']] and len(self.logs)==i and not slot.pending and
             slot.token==marker(i),'ordered consumption')
        start=clock()-self.origin
        rot=rotor.rotation(self.fold,i)
        self.check.consume(self.storage[j],slot.ref,self.fold,rot,slot.token)
        stop=clock()-self.origin
        need(0<start<stop,'consumer clock')
        self.logs.append([i,rot,slot.token,self.open[j][1],self.desc['bytes'],start,stop])
        self.open[j]=None
    def wrap(self,Reader):
        queue=self
        class Receipt:
            def __init__(self,i,future):
                self.i,self.future=i,future
            def result(self):
                queue.consume(self.i)
                return self.future.result()
        class InputReader(Reader):
            def submit(self,i,view):
                need(view is queue.slots[i%D].hashes[0],'reader position')
                return Receipt(i,super().submit(i,view))
        def create(scope,chain,block):
            n=queue.readers;queue.readers+=1
            need(n<5 and chain==(n>=3) and block==0,'reader order')
            return (InputReader if n==0 else Reader)(scope,chain,block)
        return create
    def close(self,n):
        need(self.jobs==len(self.logs)==n and self.readers==5 and self.open==[None]*D,'drain')
        return dict(description=self.desc,marks=self.logs)
def prepare_final(s):
    # The host reference exists by the time the deferred download is submitted.
    # Complement the entire current input, all output words and both guard regions.
    import numpy as np
    need(s.pending and s.back.size==I+2*PAD and s.result.size==B+2*PAD and
         s.packet.shape==s.back.shape and s.ref.shape==s.test.shape==(f.W,),'receive layout')
    need(not np.shares_memory(s.packet,s.back) and not np.shares_memory(s.ref,s.test),'separate storage')
    np.bitwise_not(s.packet,out=s.back)
    np.bitwise_not(s.ref,out=s.test)
    s.result[:PAD].fill(s.token^255);s.result[-PAD:].fill(s.token^255)
class Host(tr.Host):
    def __init__(self,eng,desc,check,origin):
        import numpy as np
        super().__init__(eng)
        for s in self.slots:
            s.actual=np.empty_like(s.result)
        self.prefix=Prefix(self.slots,desc,check,lambda n:np.empty(n,'u1'),origin)
    def launch(self,s,host):
        import prefix112
        need(host is False,'late download')
        q=self.prefix;i,page=q.reserve(s)
        super().launch(s,host)
        rot=rotor.rotation(q.fold,i)
        page[PAD:-PAD]=prefix112.expected(s.test,q.fold,rot,s.token)
        q.queued(i,len(t.schedule(q.fold,rot)))
        s.actual[:]=s.result
    def download(self,s):
        prepare_final(s)
        s.back[:]=s.packet
        s.result[:]=s.actual
        super().download(s)
class Device(d.Driver):
    def download(self,s):
        prepare_final(s)
        super().download(s)
    def __init__(self,es,watch,entry,code,check):
        import numpy as np
        desc=entry['prefix']
        super().__init__(es,watch,entry,code)
        self.prefix=None
        if desc is None:return
        need(enc(entry['executable'])==enc(g.r.identity(106,'c31')),'device chain')
        cu=self.cu
        def page(n):
            p=Ptr()
            cu('cuMemAllocHost_v2',ref(p),Addr(n));es.callback(cu,'cuMemFreeHost',p)
            need(p.value and p.value%16==0,'page alignment')
            return np.ctypeslib.as_array((c.c_uint8*n).from_address(p.value))
        self.prefix=q=Prefix(self.slots,desc,check,page,watch.t0)
        es.callback(self.sync)
        self.plans=rotor.build(self.slots,q.storage,q.fold)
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
        cu('cuMemsetD8Async',Addr(s.dst.value+PAD),0x70,Addr(B),up)
        cu('cuEventRecord',b,up)
        cu('cuStreamWaitEvent',core,b,0)
        cu('cuEventRecord',k,core)
        n=copies.submit(cu,self.fn,self.v['grid'],self.v['threads'],core,s.program,steps)
        cu('cuEventRecord',z,core)
        if q is not None:q.queued(i,n)
        else:need(n==0,'unscheduled copies')
        self.launches+=len(s.program);self.groups+=1
        s.pending=True
def segment(driver,mode,args,watch,origin):
    import run74
    jobs,engines,Reader,books=args
    q=getattr(driver,'prefix',None)
    verify=q.wrap(Reader) if q is not None else Reader
    data=run74.execute(mode,'late',driver,jobs,engines,verify,books,watch,origin)
    proof=None if q is None else q.close(data['units'])
    return data,proof
