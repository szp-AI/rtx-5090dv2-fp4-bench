"""CPU-only copy and stream simulation. Replace the computation with a copy of the expected result."""
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
from types import SimpleNamespace as Box
from time import perf_counter
import sys,ctypes as ct,numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base144 import p,t,sub,prep,score,design,need,expected_counts,NAMES
import load144 as acq, mock143
S=sub.STRIDE;P=sub.PAD;B=sub.BODY
def fake_inputs(folder):
    q=t.plans()
    refs=prep.build(96,folder,q)
    return dict(refs=refs,masks=prep.verify(q,96,refs),images={})
class Machine(mock143.Fake):
    def __init__(self,data,fault=None):
        super().__init__()
        self.data=data
        self.fault=fault
        self.root=sub.P(1)
        self.q=Box(SYS=None)
        self.t0=0
        self.host=[x for xy,_,_ in data['refs'] for x in xy]
        self.gold=[t.fast.flat(y) for _,y,_ in data['refs']]
        self.chips={};self.ptr=1<<36
        self.mem=np.empty(4*S,'u1')
        self.writes=self.reads=self.head=self.guard_index=self.marked=self.reserves=0
        self.stamp=12000000000
        self.doc={'rows':[],'draws':[],'witness':{'capacity':{k:(3 if k=='q0' else 1) for k in NAMES}}}
    def card(self,stack,arms,images,home):
        need(arms==p.plan()['arms'] and images=={} and home is None,'fake card only')
        fn={name:sub.P(100+j) for j,name in enumerate(NAMES)}
        return self,self.root,sub.P(2),sub.P(3),fn,self.doc['witness']['capacity'].copy(),self.alloc
    def alloc(self,n):
        if not self.head:
            self.head=1
            need(n==4*S,'output space')
            return sub.U(self.ptr)
        i=self.head-1
        a=(i+1)<<28
        need(0<n<1<<28 and self.host[i].nbytes==n,'input space')
        self.chips[a]=[self.host[i],None,0]
        self.head+=1
        return sub.U(a)
    def mark(self,last):
        need(not last and not self.marked,'initial binding position')
        self.marked+=1
    def guard(self,force=False):
        n=self.guard_index
        need(force==(n==0) and self.reads==(n-1)//2 if n else force and not self.reads,'guard positions')
        self.guard_index+=1
    def now(self):
        self.stamp+=10000
        return self.stamp
    def reserve(self):
        need(self.reads==p.VOTE and not self.reserves,'reservation point')
        self.reserves=1
    def copy(self,dst,src,n):
        size=n.value
        output=np.ctypeslib.as_array((ct.c_uint8*size).from_address(dst.value))
        if src.value in self.chips:
            item=self.chips[src.value]
            orig,y,q=item
            need(q<2 and self.reads==q*610 and size==y.size and np.all(output!=y),'inverse input test')
            item[2]+=1
            end=size-1 if self.fault=='input' else size
            output[:end]=y[:end]
            return
        need(src.value==self.ptr and size==4*S and self.done and self.count==4,'joint return')
        if self.reads in (0,1,129,321,609):need(np.all(output!=self.mem),'host complement and guards')
        if self.fault=='short':
            output[:-1]=self.mem[:-1]
        elif self.fault=='read':
            at=3*S+P+71
            output[:at]=self.mem[:at];output[at+1:]=self.mem[at+1:]
        elif self.fault=='swap':
            output[:]=self.mem.reshape((4,-1))[[1,0,2,3]].ravel()
        else:output[:]=self.mem
        self.reads+=1
    def clear(self,dst,token,n,stream):
        lane,offset=divmod(self.writes%8,2)
        loc=lane*S+offset*P
        need(dst.value==self.ptr+loc and n.value==(B if offset else S) and stream is self.root,'fill bounds')
        need(token==(123 if offset else 128+(4*self.reads+lane)%120),'fill value')
        self.mem[loc:loc+n.value]=token
        self.writes+=1
    def execute(self,original,call,root,start,stop,streams,events,fn,packs,tag,origin):
        i=next(ix for ix in range(9) if packs[0][0][0].value==(1+2*ix)<<28)
        need(self.writes==8*(self.reads+1) and root is self.root and call is self,'return order')
        self.idx=i
        elapsed=iter((0,10,20,47000000))
        result=original(call,root,start,stop,streams,events,fn,packs,tag,origin,
                        lambda:self.stamp+next(elapsed))
        self.stamp+=47000000
        self.log_expected(tag,i,packs)
        return result
    def log_expected(self,tag,i,packs):
        frames=p.plan()['bundles'][i]
        for slot,(cells,argv) in enumerate(packs):
            n=frames[slot]
            require=[(1+2*n)<<28,(2+2*n)<<28,self.ptr+S*slot+P,1 if i==0 else 32768]
            need([z.value for z in cells]==require and list(argv)==[ct.addressof(z) for z in cells],'slot link')
        names=[(x[1],x[2],x[3],x[4],x[5]) for x in self.log if x[0]=='run']
        want=[]
        for h,tg in enumerate(p.plan()['packets'][tag]):
            info=p.plan()['arms'][tg]
            want.append((100+NAMES.index(tg),info['grid'],info['nt'],12 if h==1 else 11,list(packs[h][1])))
        need(names==want and len(self.log)==37,'four launches')
    def __call__(self,cmd,*values):
        if cmd=='cuMemcpyHtoD_v2':
            dst,src,n=values
            q=self.chips[dst.value];x=q[0]
            need(q[1] is None and src.value==x.ctypes.data and n.value==x.nbytes,'panel upload')
            q[1]=t.fast.flat(x).copy()
        elif cmd=='cuMemcpyDtoH_v2':self.copy(*values)
        elif cmd=='cuMemsetD8Async':
            self.clearing=True
            self.clear(*values)
        elif cmd=='cuStreamSynchronize' and self.clearing:
            need(values[0] is self.root and self.writes%8==0,'prefill sync')
            self.clearing=False
            self.fresh()
        elif cmd=='cuCtxSynchronize':pass
        else:
            if cmd=='cuLaunchKernel':
                lane=self.count
                at=lane*S+P
                i=p.bundle(self.idx)[lane]
                if self.reads in (0,1,129,321,609):need(np.all(self.mem[at:at+B]==123),'device reset')
                self.mem[at:at+B]=self.gold[i]
                if self.fault=='write' and lane==2:self.mem[at+131]=123
                if self.fault=='guard' and lane==1:self.mem[at-1]=0
                if self.fault=='repeat' and lane==3 and self.reads==130:
                    self.mem[at:at+B]=self.gold[self.idx]
            super().__call__(cmd,*values)
    def simulate(self):
        old=sub.execute
        bits=iter([(i//3)%2 for i in range(288)])
        with ExitStack() as xe:
            xe.enter_context(patch.object(t.u,'card',self.card))
            xe.enter_context(patch.object(acq,'now',self.now))
            xe.enter_context(patch.object(acq.secrets,'randbits',lambda n:next(bits)))
            xe.enter_context(patch.object(sub,'execute',lambda *a:self.execute(old,*a)))
            acq.phase(xe,self,self,self.doc,self.data,self.reserve)
        need(not self.alive and self.reads==610 and self.writes==4880 and self.marked==self.reserves==1
            and self.guard_index==1221 and all(q[2]==2 for q in self.chips.values()),'closed simulation')
        need(expected_counts()==self.doc['transfers'],'all outputs')
        summary=score.evaluate(score.score_rows(self.doc['rows']),[x[-1] for x in self.doc['draws']],False)
        need(not summary['eligible'],'mock cannot advance')
        return self.doc['transfers']
def demo(folder):
    t0=perf_counter();d=fake_inputs(folder)
    failed=0
    for fault in ['input','guard','write','read','short','swap','repeat']:
        try:Machine(d,fault).simulate()
        except ValueError as err:
            expected={'input':'input readback','guard':'slot boundaries','write':'FP32 word mismatch',
                'short':'slot boundaries','read':'FP32 word mismatch','swap':'slot boundaries','repeat':'FP32 word mismatch'}
            need(str(err)==expected[fault],'unexpected rejection '+str(err))
            failed+=1
        else:raise AssertionError(fault)
    print('CPU transfers, deliberate failures detected',failed,flush=True)
    v=Machine(d).simulate()
    print('CPU only',v,round(perf_counter()-t0,2),'s')
if __name__=='__main__':demo(Path(sys.argv[1]).resolve(strict=True))
