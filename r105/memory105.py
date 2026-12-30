"""In-memory exercise of actual argument construction and output retention. Never open a CUDA context."""
from pathlib import Path
import sys,ctypes as c
from time import perf_counter_ns as tick
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan105 as p,proof105 as proof,verify105 as check
from plan105 import need
import device as u,numpy as np
class Memory:
    def __init__(self,q,inputs):
        self.inputs=inputs;self.arms=q['arms'];self.np=np
        self.t0=tick()
        self.watch=self
        self.host=np.empty(u.STRIDE,'u1')
        self.bank=np.empty_like(self.host)
        self.dst=self.bank[u.PAD:-u.PAD].view('<f4')
        self.out=u.U(11000)
        self.stream=222
        self.start=1;self.stop=2
        self.fs={k:k for k in self.arms}
        self.ins=[[[u.U(100+i),u.U(200+i),u.U(self.out.value+u.PAD),u.J(0)]] for i in range(44)]
        self.seen=False
        self.record=[];self.checks=0
        self.scratch=np.empty(p.WORDS,'<f4')
        self.fault=None
        self.slots={}
    def guard(self):
        need(not self.seen,'open event')
        self.checks+=1
    def cu(self,key,*args):
        if key=='cuEventRecord':
            event,stream=args
            need(stream==self.stream and event==(2 if self.seen else 1),'order')
            self.seen=not self.seen
        elif key=='cuEventElapsedTime':
            need(not self.seen and args[1:]==(1,2),'event')
            args[0]._obj.value=.125
        elif key=='cuStreamSynchronize':
            need(not self.seen and args==(self.stream,),'sync')
        elif key=='cuMemsetD8Async':
            dst,value,n,stream=args
            need(not self.seen and dst is self.out and n.value==u.STRIDE and stream==self.stream,'initialize')
            self.bank.fill(value)
        elif key=='cuMemcpyHtoD_v2':
            dst,src,n=args
            need(not self.seen and dst.value==self.out.value+u.PAD and n.value==self.dst.nbytes,'signed C')
            [v]=[q for q in self.inputs[2].values() if q.ctypes.data==src.value]
            self.dst[:]=v
            if self.fault=='upload':self.bank[u.PAD]^=1
        elif key=='cuMemcpyDtoH_v2':
            dst,src,n=args
            need(not self.seen and dst.value==self.host.ctypes.data and src is self.out and n.value==u.STRIDE,'copy')
            self.host[:]=self.bank
        elif key=='cuLaunchKernel':
            tag,grid,one,two,nt,three,four,sz,stream,argv,last=args
            a=self.arms[tag]
            need(self.seen and (grid,nt)==(a['grid'],a['nt']) and stream==self.stream and
                 (one,two,three,four,sz,last)==(1,1,1,1,0,None),'shape')
            cells=[self.slots[ptr] for ptr in argv]
            need(all(type(x) is u.U for x in cells[:3]) and all(type(x) is u.J for x in cells[3:]),'ABI')
            av,bv,out,n,*flags=[v.value for v in cells]
            need(len(flags)==int(tag in p.NEW) and out==self.out.value+u.PAD and av+100==bv,'arguments')
            self.record.append([n]+flags)
            np.multiply(self.inputs[1][av-100][1].reshape(-1),np.float32(n),out=self.scratch)
            if flags==[1] and self.fault!='reset':self.dst+=self.scratch
            else:self.dst[:]=self.scratch
            if self.fault=='swap':self.dst[0],self.dst[1]=float(self.dst[1]),float(self.dst[0])
            if self.fault=='padding':self.bank[-1]^=1
        else:raise ValueError('unexpected '+key)
def main():
    q=p.schema();inputs=proof.inputs_for(q)
    w=Memory(q,inputs)
    real=proof.params
    def args(work,i,items):
        a=real(work,i,items)
        work.slots={c.addressof(x):x for cells,_ in a for x in cells}
        return a
    proof.params=args
    try:
        rows=[r for r in q['cases'] if r[0]=='mixed' or r[1] in (0,16)]
        prior=None;end=0;cnt=0
        for r in rows:
            w.record.clear()
            v,prior=proof.one(w,q,inputs,prior,r)
            need(p.sequence(q,r)==w.record,'chain')
            end=check.check_row(q,v,r,end);cnt+=v['launches']
        need(w.checks==2*len(rows),'monitor')
        row=next(r for r in rows if r[6]=='plus')
        for fault in ('upload','padding','reset','swap'):
            w.fault=fault
            try:proof.one(w,q,inputs,None,row)
            except ValueError as e:
                need(str(e) in ('C upload','guard words','FP32 mismatch'),'wrong failure')
            else:raise AssertionError('missed '+fault)
        print('CPU simulated only. Outputs',len(rows),'launches',cnt,'faults',4)
    finally:proof.params=real
if __name__=='__main__':main()