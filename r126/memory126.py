"""Synthetic CPU memory model. Never opens a counter, creates a trial lock or writes an acquisition."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick
from unittest.mock import patch
from types import SimpleNamespace
import sys,ctypes as c,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan126 as plan,core126 as core,review126 as check
from parents126 import need,sha,enc,ROOT,receiver as rx,runner,schedule as p
sys.path.insert(0,str(ROOT/'r61'))
import numpy as np,device as u
class Backend:
    def __init__(self,stage,inputs,q):
        self.stage=stage;self.q=SimpleNamespace(SYS=None)
        self.ptr=u.U(2**31)
        self.stream=u.P(1);self.start=u.P(2);self.stop=u.P(3)
        self.fs={k:u.P(100+i) for i,k in enumerate(p.TAGS)}
        self.query=q
        self.data=inputs if stage=='trial' else inputs[0]
        self.upload={};self.seen=[]
        self.n=0;self.region=False;self.event=False
        self.device=np.empty(u.STRIDE,dtype='u1')
        self.guardlog=[];self.marks=[]
        self.t0=tick()
        self.skip=None
    def card(self,stack,arms,images,home):
        need(home is None and arms==self.query['arms'] and images is None,'recorder')
        caps={k:(a['grid']//170 if k in p.BASE else 1) for k,a in arms.items()}
        p.capacity(self.query,caps)
        return self.call,self.stream,self.start,self.stop,self.fs,caps,self.alloc
    def guard(self,force=False):
        need(not self.event and not self.region,'monitor bracket')
        self.guardlog.append(force)
    def mark(self,z):
        need(int(z)==len(self.marks),'mark order')
        self.marks.append(z)
    def alloc(self,size):
        n=self.n;self.n+=1
        if not n:
            need(size==4*u.STRIDE,'stride')
            return self.ptr
        i,a=divmod(n-1,2)
        row=self.data[i][0][a]
        need(row.nbytes==size and size in (18360,12533760),'source shape')
        return u.U(4096+n)
    def push(self):
        need(not self.region and not self.event,'push');self.region=True
    def pop(self):
        need(self.region and not self.event,'pop');self.region=False
    def call(self,name,*args):
        if name=='cuMemcpyHtoD_v2':
            dst,addr,size=args
            i,a=divmod(dst.value-4097,2)
            x=self.data[i][0][a]
            need(addr.value==x.ctypes.data and size.value==x.nbytes,'upload')
            self.upload[dst.value]=x.copy()
        elif name=='cuMemcpyDtoH_v2':
            dst,src,n=args
            raw=np.ctypeslib.as_array((c.c_ubyte*n.value).from_address(dst.value))
            if src.value in self.upload:
                x=rx.view(self.upload[src.value])
                need(not np.shares_memory(x,raw) and np.all(raw==np.bitwise_not(x)),'upload prefill')
                raw[:]=x
                if self.skip=='input':raw[-1]^=255
                return
            need(src is self.ptr and n.value==u.STRIDE and not self.event,'output pointer')
            need(np.array_equal(raw,np.bitwise_not(self.device)),'prefill')
            if self.skip is None:raw[:]=self.device
            else:
                off,size=self.skip
                raw[:off]=self.device[:off]
                raw[off+size:]=self.device[off+size:]
        elif name=='cuMemsetD8Async':
            out,b,n,s=args
            need(s is self.stream and not self.event,'memset stream')
            if b==0x96:
                need(out is self.ptr and n.value==u.STRIDE,'marker')
                self.device.fill(0x96)
            else:
                need(out.value==self.ptr.value+u.PAD and b==0x70 and n.value==rx.BODY,'finite')
                need(np.all(self.device==0x96),'full reset')
                self.device[u.PAD:-u.PAD].fill(b)
        elif name=='cuEventRecord':
            ev,s=args
            need(ev is (self.stop if self.event else self.start) and s is self.stream,'event')
            self.event=not self.event
        elif name=='cuStreamSynchronize':
            need(not self.event and args==(self.stream,),'synchronize')
        elif name=='cuEventElapsedTime':
            v,x,y=args
            need(x is self.start and y is self.stop and not self.event,'elapsed')
            v._obj.value=1.0
        elif name=='cuLaunchKernel':
            f,g,y,z,nt,h,d,shared,s,argv,extra=args
            phase,i,slot,tag,grid,threads,n,gold=self.active
            need(f is self.fs[tag] and g==grid and nt==threads and s is self.stream and self.event and
                 y==z==h==d==1 and shared==0 and extra is None and self.region==(phase=='profiled'),'launch')
            arg=[(u.U if k<3 else u.J).from_address(v).value for k,v in enumerate(argv)]
            need(arg==[4097+i*2,4098+i*2,self.ptr.value+u.PAD,n],'base and parameter')
            need(np.all(self.device[u.PAD:-u.PAD]==0x70),'finite prefill')
            self.device[u.PAD:-u.PAD]=rx.view(gold)
            self.seen.append([phase,i,slot,tag])
        else:raise ValueError('unexpected driver call')
    def start_job(self,source,row):
        self.active=[*row[:-1],plan.expected(source,row)]
    def start_profile(self,row):
        phase,i,slot,key=row
        a=self.query['arms'][key]
        _,y,n=self.data[i]
        self.active=[phase,i,slot,key,a['grid'],a['nt'],n,y]
    def setup(self,stack,doc):
        stack.enter_context(patch.object(u,'card',self.card))
        return core.Receiver(stack,self,doc,self.query['arms'],None,self.data,self,self.stage)
def fixture(folder,q):
    import json
    info=json.loads((ROOT/'r95/inputs95.json').read_bytes())
    meta,inputs=p.old.numeric95.build(folder,info['data']['seeds'],False)
    need(enc(meta)==enc(info['data']),'R95')
    inputs[0]=p.old.probe.acquire()
    need([sha(memoryview(y)) for _,y,n in inputs]==q['outputs'],'R101 output list')
    return inputs
def profile(w,b,doc,row):
    b.start_profile(row)
    runner.launch(w,doc,*row,*((b.push,b.pop) if row[0]=='profiled' else ()))
def numeric(w,b,src,row):
    b.start_job(src,row)
    core.one(w,src,row)
def run(k,q,source,full):
    b=Backend(k,source,q)
    d=dict(rows=[],input_readback=[])
    with ExitStack() as es:
        w=b.setup(es,d)
        if k=='trial':
            # Deterministic synthetic choices only exercise the ABI. No real assignments here.
            rows=list(p.order([int(i.bit_count()%2) for i in range(1728)]))
            if not full:rows=rows[:24]+rows[-16:]
            for row in rows:profile(w,b,d,row)
        else:
            rows=q['order']
            if not full and k=='basis':rows=rows[:16]+rows[256:269]+rows[-16:]
            for row in rows:numeric(w,b,source,row)
        actual=w.finish()
        b.mark(True)
        need(b.marks==[False,True] and b.guardlog==[True]+[False]*2*len(rows),'guard calls')
        need(len(b.seen)==len(rows) and all(list(r[:4])==s for r,s in zip(rows,b.seen,strict=True)),'row order')
        if full or k=='partial':
            need(actual==check.stats(k,d),'counts')
            if k=='partial':check.check_rows(q,d)
            if k=='basis':check.proof_check.check_rows(q,d)
        print('CPU memory',k,len(rows),actual['results']*p.WORDS,flush=True)
def missing(q,src):
    count=0
    for fail,reason in [('input','input bytes'),((0,1),'boundary'),((u.STRIDE-1,1),'boundary'),
                        ((u.PAD,4),'FP32 result'),((u.STRIDE-u.PAD-1,1),'FP32 result')]:
        b=Backend('partial',src,q)
        b.skip=fail
        with ExitStack() as es:
            try:
                w=b.setup(es,dict(rows=[],input_readback=[]))
                numeric(w,b,src,q['order'][0])
            except ValueError as exc:need(str(exc)==reason,'different failure '+str(exc));count+=1
            else:raise ValueError('missed omission')
    print('omissions',count,flush=True)
def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('reference',type=Path)
    cli.add_argument('--all',action='store_true')
    args=cli.parse_args()
    plans=plan.axes()
    src=plan.references(plans)
    missing(plans['partial'],src['partial'])
    for k in ('partial','basis'):run(k,plans[k],src.pop(k),args.all)
    run('trial',plans['trial'],fixture(args.reference,plans['trial']),args.all)
if __name__=='__main__':main()
