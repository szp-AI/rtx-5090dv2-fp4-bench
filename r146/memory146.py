"""Exercise the actual queue methods with host allocations and synthetic CUDA handles."""
from pathlib import Path
from time import perf_counter_ns
from collections import Counter
from contextlib import ExitStack
from types import SimpleNamespace
from base64 import b64encode
import argparse,sys,ctypes as ct,gzip,gc
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base146 import z,r,f,p,enc,need,sha,audit
from driver146 import Driver,U,P,PAD,I,B,D,tr
class Sim:
    def __init__(self,eng,profile):
        import numpy as np
        self.np=np;self.eng=eng;self.profile=profile
        self.arrays={};self.handles=100;self.clock={};self.at={}
        self.calls=Counter();self.index=0;self.copied=0;self.returned=0
        self.tokens=Counter();self.slot=None;self.streams=[];self.closed=False;self.faults=0
    def allocate(self,n):
        q=self.np.empty(n,'u1')
        ptr=q.ctypes.data
        need(ptr%16==0 and ptr not in self.arrays,'host allocation')
        self.arrays[ptr]=q
        return U(ptr)
    def handle(self,stream=False):
        self.handles+=1
        if stream:
            self.clock[self.handles]=0
            self.streams.append(self.handles)
        return P(self.handles)
    def backend(self):
        root=self.handle(True)
        fn={k:self.handle() for k in self.profile['arms']}
        self.fn=fn
        return self,root,self.handle(),self.handle(),fn,self.profile['blocks'],self.allocate
    def launch(self,args):
        fn,g,g1,g2,w,w1,w2,extra,stream,argv,tail=args
        i=self.index;j=i%4
        name=self.profile['order'][j];arm=self.profile['arms'][name]
        need(fn is self.fn[name] and (g,g1,g2,w,w1,w2,extra,tail)==(arm['grid'],1,1,arm['nt'],1,1,0,None),'grid')
        need(stream.value==self.streams[3 if j==1 else 2] and len(argv)==4,'computation queue')
        a,d,b=[U.from_address(argv[k]).value for k in range(3)]
        loops=ct.c_uint.from_address(argv[3]).value
        slot=self.driver.slots[i%D]
        need(loops==32768 and d-a==tr.SKIP and a==slot.src.value+PAD and b==slot.dst.value+PAD,'ABI')
        body=self.arrays[b-PAD][PAD:-PAD]
        need((body==123).all() and self.np.array_equal(slot.data,self.arrays[a-PAD][PAD:-PAD]),'initialized buffers')
        self.eng.emulate(SimpleNamespace(a=a,b=b))
        need(not (body==123).any(),'output domain')
        self.clock[stream.value]+=(73000 if j==1 else 49000)
        self.index+=1
    def copy(self,name,args):
        target,source,n,queue=args
        dst,src,size=target.value,source.value,n.value
        if name=='cuMemcpyHtoDAsync_v2':
            slot=self.driver.slots[self.index%D]
            need(size==I and slot.src.value+PAD==dst and src==slot.a and queue.value==self.streams[1],'input copy')
            self.copied+=size
        else:
            slot=self.driver.slots[(self.returned//2)%D]
            k=self.returned%2
            need(queue.value==self.streams[4] and (src,dst,size)==(
                (slot.src.value,slot.back.ctypes.data,I+2*PAD) if k else
                (slot.dst.value,slot.result.ctypes.data,B+2*PAD)),'paired returns')
            if k:need((slot.packet^slot.back==255).all(),'complemented input')
            else:need((slot.ref^slot.test==4294967295).all(),'complemented result')
            self.returned+=1
        ct.memmove(dst,src,size)
        if name=='cuMemcpyDtoHAsync_v2' and not k:
            # A single omitted byte at a position where the previous initial value matched.
            body=slot.result[PAD:-PAD];hit=body==112
            expected=[261120,228480][(slot.pos//16)%2]
            need(self.np.count_nonzero(hit)==expected,'old collision count')
            offset=int(hit.argmax())
            need(offset%4==2 and body[offset]==112,'old overlap')
            body[offset]=123
            try:self.eng.compare(slot)
            except ValueError as e:
                need(str(e)=='compare','mismatch source')
                self.faults+=1
            else:raise ValueError('single omission missed')
            finally:body[offset]=112
        self.clock[queue.value]+=25000
    def __call__(self,key,*args):
        self.calls[key]+=1
        if key=='cuDeviceGetAttribute':
            need(args[1:]==(31,0),'device attribute');args[0]._obj.value=1
        elif key in ('cuStreamCreate','cuEventCreate'):
            if key=='cuStreamCreate':need(args[1]==1,'nonblocking')
            args[0]._obj.value=self.handle(key=='cuStreamCreate').value
        elif key=='cuMemAllocHost_v2':
            args[0]._obj.value=self.allocate(args[1].value).value
        elif key=='cuMemGetInfo_v2':
            args[0]._obj.value=8*2**30;args[1]._obj.value=12*2**30
        elif key=='cuMemsetD8Async':
            dest,value,n,stream=args
            need(stream.value==self.streams[1],'fill stream')
            slot=self.driver.slots[self.index%D]
            need((dest.value,value,n.value) in [
                (slot.src.value,slot.token,I+2*PAD),(slot.dst.value,slot.token,B+2*PAD),
                (slot.dst.value+PAD,123,B)],'fill extent')
            self.tokens[value]+=1
            ct.memset(dest.value,value,n.value)
            self.clock[stream.value]+=3000
        elif key in ('cuMemcpyHtoDAsync_v2','cuMemcpyDtoHAsync_v2'):self.copy(key,args)
        elif key=='cuLaunchKernel':self.launch(args)
        elif key=='cuEventRecord':
            ev,st=args
            self.at[ev.value]=self.clock[st.value]
        elif key=='cuStreamWaitEvent':
            st,ev,flag=args
            need(flag==0 and ev.value in self.at,'wait on submitted event')
            self.clock[st.value]=max(self.at[ev.value],self.clock[st.value])
        elif key=='cuEventElapsedTime':
            v,start,end=args
            dt=self.at[end.value]-self.at[start.value]
            need(dt>=0,'negative device time')
            v._obj.value=dt/1e6
        elif key=='cuEventSynchronize':need(args[0].value in self.at,'complete event')
        elif key=='cuStreamSynchronize':need(args[0].value in self.clock,'complete stream')
        elif key=='cuCtxSynchronize':self.closed=True
        elif key in ('cuMemFreeHost','cuStreamDestroy_v2','cuEventDestroy_v2'):need(self.closed,'release order')
        else:raise ValueError(key)
class Exercise(Driver):
    def __init__(self,stack,mock,profile):
        self.trace=[]
        self.setup(stack,profile,mock.backend())
        mock.driver=self
    def wait(self,s):
        self.trace.append(super().wait(s))
        # Do not put invented CUDA durations into any host performance record.
        return [0]*6
def exercise(plans,raw,engines,Reader,name):
    mode='rehearsal'
    profile=z.profile(name,{name:1,'q0':3})
    jobs,books,records=f.assemble(plans,raw,mode)
    n=len(jobs);packet=n//4
    sim=Sim(engines[0],profile)
    with ExitStack() as stack:
        driver=Exercise(stack,sim,profile)
        data,extra=r.queue.segment(driver,mode,(jobs,engines,Reader,books),None,perf_counter_ns())
        need(extra is None and driver.groups==n==64 and len(driver.trace)==n,'real host receipts')
        for i,(total,v) in enumerate(driver.packets):
            bounds=z.sub.consistency('P/'+name,total,v)
            need(bounds[0]>0 and [x[2] for x in v]==[x[2] for x in driver.trace[i*4:i*4+4]],'common events')
            need([x[2] for x in v]==[49000,73000,49000,49000],'queues')
    need(sim.faults==n and sim.copied==n*I and sim.index==n and sim.returned==2*n and len(sim.arrays)==5*D and
         sim.tokens[123]==n and sum(sim.tokens.values())==3*n and set(sim.tokens)=={105,123,150},'copies')
    expect=dict(cuDeviceGetAttribute=1,cuStreamCreate=4,cuEventCreate=38,cuMemAllocHost_v2=18,cuMemGetInfo_v2=1,
        cuMemsetD8Async=3*n,cuMemcpyHtoDAsync_v2=n,cuMemcpyDtoHAsync_v2=2*n,cuLaunchKernel=n,cuEventRecord=26*packet,
        cuStreamWaitEvent=13*packet,cuEventElapsedTime=41*packet,cuEventSynchronize=n+packet,cuStreamSynchronize=5,
        cuCtxSynchronize=1,cuMemFreeHost=18,cuStreamDestroy_v2=4,cuEventDestroy_v2=38)
    need(sim.calls==expect,'submission count')
    doc=r.prior_runner.base(mode,sha(b'host-only'),None,None)
    doc.update(complete=True,identity=None,segment=data,packets=[])
    out=audit.check(doc,records,None,doc['series'])
    blob=gzip.compress(enc(doc),mtime=0,compresslevel=1)
    need(enc(audit.evaluate(blob,plans,raw,None,doc['series']))==enc(dict(out,source=sha(blob))),'saved host data')
    return [name,sim.faults,expect,b64encode(blob).decode(),dict(out,source=sha(blob))]
def cli():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine',type=Path);parser.add_argument('decks',nargs=2,type=Path)
    parser.add_argument('--pipe',action='store_true')
    x=parser.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolated interpreter')
    plans,raw=f.load_decks(x.decks)
    engines,Reader=r.prior_runner.components(x.engine.resolve(strict=True),plans)
    outputs=[]
    for name in p.HIGH:
        outputs.append(exercise(plans,raw,engines,Reader,name));gc.collect()
    need(len({v[-1]['record'] for v in outputs})==1,'same input series')
    if x.pipe:print(enc(['host memory only',outputs]).decode())
    else:print('CPU only',len(outputs)*64,'jobs',len(outputs)*64*f.W,'words',outputs[0][-1]['record'])
if __name__=='__main__':cli()
