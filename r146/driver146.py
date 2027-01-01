"""One upload queue, two computation queues, a timing join and one deferred receipt queue."""
from pathlib import Path
import ctypes as ct,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base146 import z,r,f,t,need,sha,enc,marker
tr=r.dr.t
P,U,F,ref=tr.Ptr,tr.Addr,tr.Float,tr.ref
PAD,I,B,D=tr.PAD,tr.I,tr.B,tr.D
need(D==6 and f.FLIGHT==3 and PAD==16384 and I==12552120 and tr.SKIP==12533760 and
     B==16711680 and B+2*PAD==t.u.STRIDE,'buffer sizes')
class Driver(tr.Driver):
    def __init__(self,stack,watch,choice,images):
        need(enc(choice)==enc(z.profile(choice['candidate'],choice['blocks'])),'dual profile')
        arms=choice['arms']
        code={k:images[k] for k in arms}
        need(all(sha(v)==arms[k]['image'] for k,v in code.items()),'kernel images')
        hardware=t.u.card(stack,arms,code,watch.q.SYS)
        self.setup(stack,choice,hardware)
    def setup(self,stack,choice,hardware):
        import numpy as np
        self.cu,self.main,first,last,self.fn,self.blocks,alloc=hardware
        cu=self.cu
        need(self.blocks==choice['blocks'] and set(self.fn)==set(self.blocks),'same occupancy')
        self.arms,self.order=choice['arms'],choice['order']
        flag=ct.c_int()
        cu('cuDeviceGetAttribute',ref(flag),31,0)
        need(flag.value==1,'concurrent kernel capability')
        def stream():
            s=P()
            cu('cuStreamCreate',ref(s),1);stack.callback(cu,'cuStreamDestroy_v2',s)
            return s
        def event(block=False):
            e=P()
            cu('cuEventCreate',ref(e),int(block));stack.callback(cu,'cuEventDestroy_v2',e)
            return e
        self.up,self.left,self.right,self.down=[stream() for _ in range(4)]
        self.streams=(self.up,self.left,self.right,self.down,self.main)
        self.joins=[(first,last),(event(),event())]
        def page(n):
            p=P()
            cu('cuMemAllocHost_v2',ref(p),U(n));stack.callback(cu,'cuMemFreeHost',p)
            need(p.value and p.value%16==0,'pinned allocation')
            return np.ctypeslib.as_array((ct.c_uint8*n).from_address(p.value))
        self.slots=[]
        for _ in range(D):
            s=tr.Slot(page)
            s.src=alloc(I+2*PAD);s.dst=alloc(B+2*PAD)
            s.args,s.program=r.dr.pack(s.src.value,s.dst.value,dict(args=[[32768]]))
            s.events=[event(j==5) for j in range(6)]
            self.slots.append(s)
        handles=[e.value for a in self.joins for e in a]+[e.value for s in self.slots for e in s.events]
        need(len(set(handles))==40 and all(handles) and len({s.value for s in self.streams})==5,'distinct handles')
        free=U();total=U()
        cu('cuMemGetInfo_v2',ref(free),ref(total))
        need(free.value>=4*2**30,'free device memory')
        self.groups=self.launches=self.received=self.downloaded=0
        self.packets=[]
        # This callback runs before any pinned memory, events, or streams are released.
        stack.callback(cu,'cuCtxSynchronize')
    def launch(self,s,host):
        i=self.groups;j=i%4
        need(host is False and not s.pending and self.slots[i%D] is s and
             self.received==max(0,i+1-f.FLIGHT) and self.downloaded==max(0,i-1),'queue rotation')
        s.pos=i
        cu=self.cu;up=self.up
        start,stop=self.joins[(i//4)%2]
        a,b,k,z0,_,_=s.events
        cu('cuEventRecord',a,up)
        cu('cuMemsetD8Async',s.src,s.token,U(I+2*PAD),up)
        cu('cuMemcpyHtoDAsync_v2',s.args[0],P(s.a),U(I),up)
        cu('cuMemsetD8Async',s.dst,s.token,U(B+2*PAD),up)
        cu('cuMemsetD8Async',s.args[2],marker.TOKEN,U(B),up)
        cu('cuEventRecord',b,up)
        if not j:
            cu('cuStreamWaitEvent',self.main,b,0)
            cu('cuEventRecord',start,self.main)
        core=self.right if j==1 else self.left
        if j<2:cu('cuStreamWaitEvent',core,start,0)
        cu('cuStreamWaitEvent',core,b,0)
        cu('cuEventRecord',k,core)
        label=self.order[j];g=self.arms[label]
        cu('cuLaunchKernel',self.fn[label],g['grid'],1,1,g['nt'],1,1,0,core,s.program[0][1],None)
        cu('cuEventRecord',z0,core)
        if j==3:
            for q in (i-2,i):
                v=self.slots[q%D]
                need(v.pos==q,'join slot')
                cu('cuStreamWaitEvent',self.main,v.events[3],0)
            cu('cuEventRecord',stop,self.main)
        self.groups+=1;self.launches+=1;s.pending=True
    def download(self,s):
        need(s.pos==self.downloaded and self.downloaded<self.groups,'download order')
        r.queue.prepare_final(s)
        super().download(s)
        self.downloaded+=1
    def elapsed(self,a,b):
        value=F()
        self.cu('cuEventElapsedTime',ref(value),a,b)
        need(0<=value.value<1200,'event interval')
        return round(value.value*1000000)
    def wait(self,s):
        i=self.received
        need(s.pos==i and i<self.downloaded,'receipt position')
        dt=super().wait(s)
        if i%4==3:
            need(len(self.packets)==i//4 and self.groups<=i+3,'read before reuse')
            first,last=self.joins[(i//4)%2]
            self.cu('cuEventSynchronize',last)
            spans=[]
            for j in range(i-3,i+1):
                t=self.slots[j%D]
                need(t.pos==j,'event lifetime')
                k,z0=t.events[2:4]
                spans.append([self.elapsed(first,k),self.elapsed(first,z0),self.elapsed(k,z0),self.elapsed(z0,last)])
            self.packets.append([self.elapsed(first,last),spans])
        self.received+=1
        return dt
    def sync(self):
        for v in self.streams:self.cu('cuStreamSynchronize',v)
        need(self.received==self.groups==self.downloaded==self.launches==4*len(self.packets)
             and not any(s.pending for s in self.slots),'terminal drain')
