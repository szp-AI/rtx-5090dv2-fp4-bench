"""No driver calls. Replay real host-side graph setup and direct submission against CPU memory.
The driver copies reference bytes on purpose. This checks dispatch, not kernel mathematics.
"""
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
from types import SimpleNamespace as Bag
from tempfile import TemporaryDirectory
import ctypes as ct,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import measure137 as m,fixture137 as fi,review137 as review,graph136 as lib,model136 as model,profile130 as profile
from base137 import need,sha,enc,graph,classic as c,ROOT,key
import plan137 as p,numpy as np,device as u
P=ct.c_void_p
def raw(addr,n):
    return np.ctypeslib.as_array((ct.c_ubyte*n).from_address(addr))
def dataset(folder):
    data=json.loads((ROOT/'r95/inputs95.json').read_bytes())['data']
    check,samples=c.scales.p.numeric95.build(folder,data['seeds'],False)
    need(enc(data)==enc(check),'input identity')
    samples[0]=c.scales.p.probe.acquire()
    need([sha(memoryview(y)) for ab,y,n in samples]==p.verify()['outputs'],'all reference results')
    return samples
class Instance(model.Driver):
    # Give every live graph and executable its own identity, even on the same input.
    def __init__(self,j,owner):
        super().__init__()
        self.kernel=owner.fs['carry'];self.stream=owner.stream
        self.handle=0x400001100+16*j;self.program=self.handle+8
        self.position=divmod(j,6)
    def cuGraphCreate(self,out,flags):
        super().cuGraphCreate(out,flags)
        model.put(out,P,self.handle)
    def cuGraphInstantiateWithFlags(self,out,g,flags):
        super().cuGraphInstantiateWithFlags(out,g,flags)
        model.put(out,P,self.program)
    def owner(self,g):need(g.value==self.handle and self.live and not self.exec,'graph object')
    def owner_ex(self,h):need(h.value==self.program and self.live and self.exec,'executable')
class Machine(profile.Fake):
    def __init__(self,z,inputs,executions):
        super().__init__(z,None)
        self.t0=0;self.q=Bag(SYS=Path('.'))
        self.z=z
        self.stream=P(0xb05000000)
        self.ev1=P(0xb06100000);self.ev2=P(0xb06200000)
        self.fs={k:P(0xb03080000+8*j) for j,k in enumerate(p.verify()['arms'])}
        self.time=12010000000
        self.steps=iter(executions)
        self.planned=executions
        self.created=[];self.handles={};self.ready=None
        self.data={};self.inputs=inputs
        self.bank=np.empty(u.STRIDE,np.uint8);self.buffers=[]
        self.state='idle';self.marker_count=0;self.pushed=False
        self.total=self.actual=self.num=self.launches=self.checks=self.ranges=0
        self.phase=None;self.bound=False;self.fault_at=None;self.skip=None
    def tick(self):
        self.time+=50
        return self.time
    def card(self,es,arms,images,home):
        need(images is None and not self.bound and home==Path('.') and set(arms)==set(self.fs),'mock card')
        return self.driver,self.stream,self.ev1,self.ev2,self.fs,self.z['device_capacity'].copy(),self.alloc
    def alloc(self,n):
        if not self.buffers:
            need(n==4*u.STRIDE,'output allocation')
            self.out=u.U(0x500000000)
            self.buffers.append(self.out)
            return self.out
        i,j=divmod(len(self.buffers)-1,2)
        x=self.inputs[i][0][j]
        need(n==x.nbytes,'A/B allocation')
        v=u.U(0x600000000+len(self.buffers)*(1<<26))
        self.buffers.append(v)
        self.data[v.value]=[x,None]
        return v
    def mark(self,last):
        need(not last and not self.bound,'mock context')
        self.bound=True
    def guard(self,force=False):
        need(force==(self.checks==0) and self.state in ('idle','fetched'),'guard order')
        self.checks+=1
        if force:
            need(len(self.created)==54 and all(t.loaded for t in self.created),'setup complete')
            self.time=13250000000
    def push(self):
        need(self.state=='fresh' and not self.pushed,'push')
        self.pushed=True
    def pop(self):
        need(self.state=='fetched' and self.pushed,'pop')
        self.pushed=False;self.ranges+=1
    def graph_call(self,name,args):
        if name=='cuFuncGetParamInfo' and (not self.ready or self.ready.exec):
            self.ready=Instance(len(self.created),self)
            self.created.append(self.ready)
            for h in (self.ready.handle,self.ready.program):self.handles[h]=self.ready
        d=self.ready
        if name in ('cuGraphExecDestroy','cuGraphDestroy','cuGraphUpload','cuGraphLaunch'):
            d=self.handles[args[0].value]
        d(name,*args)
        if name=='cuGraphLaunch':
            a,b=d.position
            need(self.tag==graph.GRAPHS[b] and a==self.i and not self.actual,'matched graph and input')
            for node in d.nodes:
                self.command(d.kernel,[k.value for k in d.rows[node][2]])
            self.launches+=1
    def command(self,k,values):
        need(self.state=='running' and k is self.fs[key(self.tag)],'module and event')
        i=self.i
        want=[q.value for q in self.buffers[2*i+1:2*i+3]]+[self.out.value+u.PAD]+self.series[self.actual]
        need(want==values,'argument bytes')
        self.actual+=1;self.total+=1
    def fill(self,dst,marker,n,stream):
        need(stream is self.stream,'fill stream')
        if marker==0x96:
            need(self.state=='idle' and dst is self.out and n.value==u.STRIDE,'initial fill')
            self.bank.fill(marker)
            self.state='boundary'
        else:
            need(marker==0x7b and self.state=='boundary' and dst.value==self.out.value+u.PAD and n.value==m.io.BODY,
                 'alternate input-independent fill')
            self.bank[u.PAD:-u.PAD].fill(marker)
            self.marker_count+=1;self.state='fresh'
    def copy(self,dst,src,n):
        size=n.value
        if src.value in self.data:
            expected,actual=self.data[src.value]
            need(size==expected.nbytes and actual is not None,'input check')
            view=raw(dst.value,size)
            need(np.array_equal(view,np.bitwise_not(actual)),'input destination')
            view[:]=actual
            return
        need(self.state=='fetched' and src is self.out and size==u.STRIDE and not self.pushed,'readback')
        view=raw(dst.value,size)
        need(np.array_equal(view,np.bitwise_not(self.bank)),'return destination')
        if self.skip is not None and self.num==self.fault_at:
            i=self.skip;view[:i]=self.bank[:i];view[i+1:]=self.bank[i+1:]
        else:view[:]=self.bank
        self.num+=1
        self.state='idle'
    def event(self,obj,stream):
        need(stream is self.stream,'record stream')
        if obj is self.ev1:
            need(self.state=='fresh','initialized output')
            phase,i,s,t=next(self.steps)
            self.i=i;self.tag=t;self.actual=0;self.series=graph.sequence(i,t)
            need(self.pushed==(phase=='profiled'),'manual range state')
            self.state='running'
        else:
            need(obj is self.ev2 and self.state=='running' and self.actual==len(self.series),'command count')
            # Simulate a complete kernel output. A transfer or dispatch failure must not pass.
            self.bank[u.PAD:-u.PAD]=m.io.view(self.inputs[self.i][1])
            self.state='recorded'
    def driver(self,f,*args):
        if f.startswith('cuGraph') or f=='cuFuncGetParamInfo':self.graph_call(f,args)
        elif f=='cuCtxGetCurrent':self.cu(f,*args)
        elif f=='cuMemsetD8Async':self.fill(*args)
        elif f=='cuMemcpyHtoD_v2':
            dst,src,n=args
            z=self.data[dst.value]
            need(z[0].nbytes==n.value and src.value==z[0].ctypes.data and z[1] is None,'input source')
            z[1]=raw(src.value,n.value).copy()
        elif f=='cuMemcpyDtoH_v2':self.copy(*args)
        elif f=='cuEventRecord':self.event(*args)
        elif f=='cuStreamSynchronize':
            need(args==(self.stream,),'sync stream')
            if self.state=='recorded':
                self.time+=30500000 if self.i else 187500
                self.state='fetched'
        elif f=='cuLaunchKernel':
            fn,gx,gy,gz,bx,by,bz,size,stream,ptr,extra=args
            variant=p.BASE if self.tag in p.BASE else graph.DIRECT
            x=self.spec['arms'][key(self.tag)]
            need(self.tag in variant and (gx,gy,gz,bx,by,bz,size)==(x['grid'],1,1,x['nt'],1,1,0)
                 and stream is self.stream and extra is None,'direct launch')
            need(len(ptr)==(4 if self.tag in p.BASE else 5),'argument count')
            self.command(fn,[k.from_address(v).value for k,v in zip([u.U]*3+[u.J]*(len(ptr)-3),ptr,strict=True)])
            self.launches+=1
        elif f=='cuEventElapsedTime':
            ptr,a,b=args
            need((a,b)==(self.ev1,self.ev2) and self.state=='fetched' and not self.pushed,'events')
            model.put(ptr,u.F,30.5 if self.i else 0.1875)
        else:raise ValueError('unexpected interface '+f)
    def closed(self):
        need(len(self.created)==54 and set(self.handles)=={y for o in self.created for y in (o.handle,o.program)},'all graphs')
        for w in self.created:w.verify()
def run(src,miss=None):
    z=fi.fixture(0)
    for q in z['groups']:q['event_ns']=[30500000]*16
    bits=[x[1] for x in z['draws']]
    programs=list(p.order(['g1','g16'],bits))
    d=Machine(z,src,programs)
    if miss is not None:d.fault_at,d.skip=miss
    d.spec=p.verify()
    stream=iter(bits)
    def rand(n):
        need(n==1,'one bit')
        return next(stream)
    data=dict(images=None,inputs=src,spec=d.spec,profiler=(d,d.api,{}))
    doc=dict(rows=[],draws=[],groups=[],plan=z['plan'],previous=z['previous'],proof_capacity=z['proof_capacity'])
    try:
        with TemporaryDirectory() as folder,ExitStack() as stack:
            for host,k,v in ((m,'ct',d),(u,'card',d.card),(m,'tick',d.tick),(lib,'tick',d.tick),
                             (m,'secrets',Bag(randbits=rand)),(m,'print',lambda *args,**kw:None)):
                stack.enter_context(patch.object(host,k,v,create=True))
            stats=m.profile(stack,d,d,doc,data,Path(folder)/'lock')
    finally:
        d.closed()
    need(miss is None and doc['verified_inputs']==18 and stats==review.transfers() and
         d.checks==2*p.END+1 and d.marker_count==p.END and d.groups==12 and d.ranges==192,'all transfers')
    times=review.clocks(doc,d.spec)
    need(times['nodes']==d.total and times['submissions']==d.launches and times['excess']==0,'all calls')
    need(sum(x.count for x in d.created)==sum(r['graph_index']>0 for r in doc['rows']),'total graphs')
    review.profile(doc,d.spec)
    doc['samples']=z['samples']
    review.setup(doc,d.spec)
    return times
if __name__=='__main__':
    need(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,'offline reference folder')
    src=dataset(Path(sys.argv[1]).resolve(strict=True))
    out=run(src)
    print('CPU data path only',out,'returned FP32 words',p.WORDS*p.END,flush=True)
    for j,off in [(0,0),(9,u.PAD),(13,u.STRIDE-u.PAD-1),(26,u.STRIDE-1)]:
        try:run(src,(j,off))
        except ValueError as e:need(str(e)==('boundary' if off in (0,u.STRIDE-1) else 'result mismatch'),'first detection')
        else:raise ValueError('missed byte')
    print('Four missing bytes rejected, all handles released. No throughput measurement.')
