"""CPU-only exercise for R61 device.Work and section_limits.fp_batch.
A recording stub accepts only the enumerated calls, never a real driver. Per-batch
timing values are discarded, no observation or enrollment is generated.
"""
from pathlib import Path
from types import SimpleNamespace as Box
from contextlib import ExitStack
from unittest.mock import patch
from time import perf_counter_ns
import sys,ctypes as ct
HERE=Path(__file__).resolve().parent
PUB=HERE if (HERE/'bound_screen.py').is_file() else HERE.parent/'public'
sys.path.insert(0,str(PUB))
import bound_screen as bs,section_limits as sl
from stream_protocol import need,read,encode,sha,WORDS,OPS,NS
PAD=16384
STRIDE=2*PAD+4*WORDS
EARLY={'card':'one card','reg':'register count','capacity':'capacity','free':'memory headroom','input':'upload'}
FAIL={'left':'boundary','right':'boundary','first':'FP32 result','last':'FP32 result','omit':'FP32 result'}
LIMIT=1<<34
def stop_external(event,argv):
    if event=='ctypes.dlopen' and argv[0] and Path(str(argv[0])).name.lower().startswith(
       ('nvcuda','nvml','cudart','pdh.','cupti')):
        raise RuntimeError('driver libraries excluded in CPU test')

class Driver:
    """Addresses supplied by the Work object are compared to known Python buffers.
    Only NumPy arrays owned by this process are read. No raw pointer reads.
    """
    def __init__(self,frames,arms,np,error):
        self.np=np;self.frames=frames;self.arms=arms;self.failure=error
        self.q=Box(SYS=Path('.'))
        self.t0=perf_counter_ns()
        self.scratch=None;self.ordinal=0;self.next=1
        self.loads=[];self.returns=[];self.writes=[];self.owned=[];self.uploads=[]
        self.inputs=[x for ab,_,_ in frames for x in ab]
        self.handles={};self.calls=0;self.steps=0;self.serial=0;self.trace=[]
        self.temp=None;self.task=None;self.issue=None
        self.memory=np.empty(4*STRIDE,'u1')
    def dll(self,path):
        need(path=='nvcuda.dll','stub scope')
        return self
    def guard(self,force=False):
        need(force==(self.calls==0),'guard form')
        self.calls+=1
        if self.failure=='guard':raise ValueError('guard stopped')
    def bind(self,ref,name):
        self.next+=1
        ref._obj.value=self.next
        self.owned.append((name,self.next))
    def done(self,name,n):
        need(self.owned.pop()==(name,n),'release order')
    def __getattr__(self,label):
        need(label.startswith('cu'),'only explicit calls')
        def call(*args):
            self.driver(label,*args)
            return 0
        return call
    def driver(self,k,*a):
        e=self.failure
        if k=='cuInit':need(a==(0,),'init')
        elif k=='cuDeviceGetCount':a[0]._obj.value=2 if e=='card' else 1
        elif k=='cuDeviceGetAttribute':a[0]._obj.value={16:170,75:12,76:0,10:32,39:1536}[a[1]]
        elif k=='cuDevicePrimaryCtxRetain':self.bind(a[0],'context');self.ctx=a[0]._obj.value
        elif k=='cuCtxSetCurrent':need(a[0].value in (self.ctx,None),'context')
        elif k=='cuDevicePrimaryCtxRelease_v2':self.done('context',self.ctx)
        elif k=='cuStreamCreate':self.bind(a[0],'stream');self.stream=a[0]._obj
        elif k=='cuStreamDestroy_v2':self.done('stream',a[0].value)
        elif k=='cuEventCreate':self.bind(a[0],'event')
        elif k=='cuEventDestroy_v2':self.done('event',a[0].value)
        elif k=='cuModuleLoadData':
            key=list(self.arms)[len(self.loads)]
            need(sha(a[1]._objects)==self.arms[key]['image'],'module digest at load')
            self.bind(a[0],'module');self.loads.append(key)
        elif k=='cuModuleUnload':self.done('module',a[0].value)
        elif k=='cuModuleGetFunction':
            need(a[2]==b'orbit' and self.owned[-1]==('module',a[1].value),'entry')
            self.next+=1;a[0]._obj.value=self.next;self.handles[self.next]=self.loads[-1]
        elif k=='cuFuncGetAttribute':
            need(a[1]==4,'register field')
            a[0]._obj.value=self.arms[self.handles[a[2].value]]['reg']+int(e=='reg')
        elif k=='cuOccupancyMaxActiveBlocksPerMultiprocessor':
            g=self.arms[self.handles[a[1].value]]
            need(a[2]==g['nt'] and a[3].value==0,'capacity request')
            a[0]._obj.value=0 if e=='capacity' else min(1536//g['nt'],65536//(g['nt']*g['reg']))
        elif k=='cuMemGetInfo_v2':a[0]._obj.value=0 if e=='free' else LIMIT;a[1]._obj.value=LIMIT
        elif k=='cuMemAlloc_v2':
            size=a[1].value
            if not self.writes:need(size==4*STRIDE,'output allocation')
            else:need(size==self.inputs[len(self.writes)-1].nbytes,'input allocation')
            self.next+=1;a[0]._obj.value=self.next*LIMIT
            self.writes.append(a[0]._obj.value);self.owned.append(('allocation',a[0]._obj.value))
        elif k=='cuMemFree_v2':self.done('allocation',a[0].value)
        elif k=='cuMemcpyHtoD_v2':
            x=self.inputs[len(self.uploads)]
            need((a[0].value,a[1].value,a[2].value)==(self.writes[-1],x.ctypes.data,x.nbytes),'upload arguments')
            self.uploads.append(x)
        elif k=='cuMemcpyDtoH_v2':
            dst,src,length=(v.value for v in a)
            if self.task is None:
                x=self.uploads[-1];buf=self.temp
                need((dst,src,length)==(buf.ctypes.data,self.writes[-1],x.nbytes),'input check')
                self.np.copyto(buf,x)
                if e=='input':buf.view('u1').flat[0]^=1
                self.temp=None;return
            j=self.reads
            need((dst,src,length)==(self.task.host.ctypes.data,self.writes[0]+j*STRIDE,STRIDE),'output read')
            need(self.phase==5 and j<self.count,'read after synchronization')
            self.task.host[:]=self.memory[j*STRIDE:(j+1)*STRIDE]
            self.reads+=1
        elif k=='cuMemsetD8Async':
            need(self.phase==0 and (a[0].value,a[1],a[2].value,a[3])==(self.writes[0],150,STRIDE*self.count,self.stream),'poison')
            self.memory[:STRIDE*self.count].fill(150);self.phase=1
        elif k=='cuStreamSynchronize':
            need(a==(self.stream,) and self.phase in (1,4),'stream')
            self.phase+=1
        elif k=='cuEventRecord':
            need(a[1] is self.stream and self.phase in (2,3),'clock order')
            need(a[0] is (self.task.start if self.phase==2 else self.task.stop),'event handle')
            if self.phase==3:need(self.slot==self.count,'all launches visible')
            self.phase+=1
        elif k=='cuEventElapsedTime':
            need(self.phase==5 and a[1:] ==(self.task.start,self.task.stop),'elapsed order')
            a[0]._obj.value=.001   # Fixed test input. No time values leave this test.
        elif k=='cuLaunchKernel':self.issue_one(*a)
        else:raise ValueError('unexpected call')
    def issue_one(self,fn,x,y,z,n,b,c,buf,stream,argv,extra):
        key='q0' if self.label=='q0_repeat' else self.label
        g=self.arms[key]
        need(self.phase==3 and self.handles[fn.value]==key and
             (x,y,z,n,b,c,buf,stream,extra)==(g['grid'],1,1,g['nt'],1,1,0,self.stream,None),'assignment')
        i=self.index;j=self.slot;slot=self.task.ins[i][j]
        need(tuple(argv)==tuple(ct.addressof(arg)for arg in slot),'argument addresses')
        args=[v.value for v in slot]
        _,out,rounds=self.frames[i]
        off=PAD+j*STRIDE
        need(args==self.writes[1+2*i:3+2*i]+[self.writes[0]+off,rounds],'argument values')
        need((rounds==1 and i==0) or (rounds==32768 and i>0),'rounds')
        fault=self.failure if j==self.issue else None
        if fault!='omit':self.memory[off:off+out.nbytes]=out.view('u1').reshape(-1)
        if fault and fault!='omit':
            index={'left':-1,'right':out.nbytes,'first':0,'last':out.nbytes-1}[fault]
            self.memory[off+index]^=1
        self.trace.append([self.ordinal,key,i,j,rounds,x,n,off])
        self.slot+=1
    def run(self,dev,ordinal,row,error=None,pos=None):
        self.failure=error;self.issue=pos;self.ordinal=ordinal
        stage,self.index,side,self.label,self.count=row
        self.slot=self.reads=self.phase=0
        before=self.calls
        result=sl.fp_batch(dev,self.task,ordinal,*row)
        need(self.phase==5 and self.slot==self.reads==self.count and self.calls==before+2 and
            result['words']==self.count*WORDS and not result['errors'] and result['boundaries'] and
            [result[k] for k in ['phase','index','side','tag','count']]==list(row),'postcondition')
    def connect(self,stack,dev,images):
        d={'fixture':True,'kind':'simulation'}
        original=self.np.empty_like
        def remember(x):
            need(self.temp is None,'unverified upload')
            self.temp=original(x);return self.temp
        with patch.object(dev,'c',Box(WinDLL=self.dll,sizeof=ct.sizeof)),patch.object(self.np,'empty_like',remember):
            self.task=dev.Work(stack,self,d,self.arms,images,self.frames)
        need(self.temp is None and len(self.uploads)==2*len(self.frames) and self.calls==1,'initialization')
        return d['device_capacity']

def denied(f,reason):
    try:f()
    except ValueError as exc:
        need(str(exc)==reason,'other failure '+str(exc));return 1
    raise ValueError('not rejected: '+reason)
def plan_test(mode,release,tool,ref):
    app,plan=bs.fixed(mode)
    frames=app.deck.prepare(release,ref)
    images=app.deck.compile_all(release,tool)
    need(bs.fixed(mode)==(app,plan),'source drift')
    import numpy as np,device as dev
    need(Path(dev.__file__).resolve()==release/'r61/device.py' and dev.STRIDE==STRIDE,'pinned Work')
    seq=list(app.design.records(plan['deck']))
    args=(frames,plan['arms'],np)
    sim=Driver(*args,None)
    with ExitStack() as stack:
        app.capacity(plan['arms'],sim.connect(stack,dev,images))
        for i,row in enumerate(seq):sim.run(dev,i,row)
        need(sim.calls==1+len(seq)*2,'guard count')
        n=len(sim.trace)
        need(n==plan['exposure']['launches'] and n*WORDS==plan['exposure']['verified_words'],'count')
        result=dict(id=sha(encode(plan)),inputs=len(frames),arms=len(sim.handles),images=len(set(map(sha,images.values()))),
            calls=n,transfers=2*len(frames),guards=sim.calls,read_bytes=n*STRIDE,words=n*WORDS,
            trace=sha(encode(sim.trace)),parts=[sum(r[4]for r in seq[k:k+512])for k in range(0,len(seq),512)])
        sample=next(r for r in seq if r[1]>0 and r[4]==4)
        num=sum(denied(lambda:sim.run(dev,0,sample,e,j),msg)for e,msg in FAIL.items()for j in range(4))
        code=len(sim.trace)
        num+=denied(lambda:sim.run(dev,0,sample,'guard'),'guard stopped')
        need(len(sim.trace)==code,'stop before call')
    need(not sim.owned,'release')
    for e,reason in EARLY.items():
        other=Driver(*args,e)
        def attempt():
            with ExitStack() as stack:other.connect(stack,dev,images)
        num+=denied(attempt,reason)
        need(not other.owned and not other.trace,'initialization cleanup')
    result['rejected']=num
    return result

def run(paths):
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolated test')
    sys.addaudithook(stop_external)
    out={'schema':'cpu-dispatch-1','gpu_runs':0,'observation':None,'cases':{}}
    for mode in ('six','mosaic'):
        out['cases'][mode]=plan_test(mode,*paths)
        print(mode,out['cases'][mode]['calls'],'mock launches',flush=True)
    return out
if __name__=='__main__':
    need(len(sys.argv)in (4,5) and sys.argv[4:]in ([],['--write']),'release tools ref')
    data=run([Path(f).resolve(strict=True)for f in sys.argv[1:4]])
    dest=HERE/'fp_route.json'
    if sys.argv[4:]:
        with dest.open('xb')as f:f.write(encode(data)+b'\n')
    need(dest.read_bytes()==encode(data)+b'\n','frozen test')
