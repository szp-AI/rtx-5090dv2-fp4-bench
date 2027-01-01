"""Exercise all five controllers with the original host cases, synthetic clocks and CPU memory.
Never loads a CUDA library or submits device work. Never emits a measurement.
"""
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
import ctypes as ct,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture139 import Context,TAGS,t,view,run,c,parent_inputs,need,enc,sha
from base139 import fast,u
import inputs139 as ins,numpy as np
P=u.P
def virtual(doc):
    series=iter(doc.get('draws',[]))
    for r in doc['rows']:
        if r['phase']=='draw' or r['phase']=='drawn' and r['slot']%9==8:
            a,_,b=next(series)
            yield a;yield b
        yield r['include_start']
        yield r['begin_ns']
        if 'submit_ns' in r:yield r['submit_ns']
        yield r['end_ns'];yield r['checked_ns']
    need(next(series,None) is None,'trailing assignment')
class Machine(Context):
    def __init__(self,k,d,inputs,masks,fault=None):
        super().__init__(k,d,fault)
        self.inputs=inputs;self.masks=masks
        self.stream=P(0x901010101)
        self.left=P(0x901010102);self.right=P(0x901010103)
        self.fs={k:P(0x902010100+i) for i,k in enumerate(d['device_capacity'])}
        self.n=0;self.guard_index=0;self.sync=0;self.events_checked=0
        self.time=virtual(d)
        self.state='new'
        self.allocations=[];self.panel={};self.reads={}
        self.out=u.U(0x600000000);self.base=self.out.value+u.PAD
        self.gpu=np.empty(u.STRIDE,dtype='u1')
        self.body=self.gpu[u.PAD:-u.PAD]
        self.input_vec=[x for xy,_,_ in inputs for x in xy]
        for rule in masks.values():
            if type(rule) is dict:self.input_vec.append(ins.seed(rule['patches']))
    def card(self,es,arms,images,home):
        need(self.state=='new' and set(arms)==set(self.fs) and images is None and home==self.q.SYS,'fake card')
        self.state='unbound'
        return self.driver,self.stream,self.left,self.right,self.fs,self.z['device_capacity'].copy(),self.alloc
    def alloc(self,n):
        need(self.state=='idle','allocation')
        if not self.allocations:
            need(n==4*u.STRIDE,'allocation size')
            self.allocations.append(self.out.value)
            return self.out
        i=len(self.allocations)-1
        x=self.input_vec[i]
        addr=u.U(0x700000000+i*(1<<28))
        need(n==x.nbytes and n<1<<28,'input bytes')
        self.allocations.append(addr.value)
        self.panel[addr.value]=(x,None)
        self.reads[addr.value]=0
        return addr
    def mark(self,last):
        need(self.state=='unbound' and last is False,'local bind')
        self.state='idle'
    def guard(self,force=False):
        j=self.guard_index
        need(force==(j==0) and self.state==('idle' if not j or j%2 else 'timed'),'guard sequence')
        self.guard_index+=1
    def row(self):return self.z['rows'][self.n]
    def pos(self):
        r=self.row()
        i=r['index']
        return i,r.get('rounds',32768 if i else 1)
    def upload(self,dst,src,size):
        x,body=self.panel[dst.value]
        need(body is None and x.nbytes==size.value,'host upload')
        y=fast.flat(x)
        need(y.ctypes.data==src.value or np.array_equal(y,np.ctypeslib.as_array((ct.c_uint8*size.value).from_address(src.value))),'source')
        self.panel[dst.value]=(x,y.copy())
    def read(self,dst,src,size):
        m=size.value
        if src.value in self.panel:
            x,y=self.panel[src.value]
            j=self.reads[src.value]
            need(x.nbytes==m and ((j==0 and self.n==0) or (j==1 and self.n==len(self.z['rows']))),'panel return')
            self.reads[src.value]+=1
            out=np.ctypeslib.as_array((ct.c_uint8*m).from_address(dst.value))
            need(np.all(out!=y),'panel prefill')
            if self.fault=='panel':m-=1
            ct.memmove(dst.value,y.ctypes.data,m)
            return
        need(self.state=='timed' and src.value==self.out.value and m==u.STRIDE,'result')
        if self.n<2 or self.n%173==0:
            out=np.ctypeslib.as_array((ct.c_uint8*m).from_address(dst.value))
            need(np.all(out!=self.gpu),'result prefill')
        if self.fault=='edge':m-=1
        if self.fault=='receive':
            j=u.PAD+2
            ct.memmove(dst.value,self.gpu.ctypes.data,j)
            ct.memmove(dst.value+j+1,self.gpu.ctypes.data+j+1,m-j-1)
        else:ct.memmove(dst.value,self.gpu.ctypes.data,m)
        self.n+=1;self.state='idle'
    def reset(self,dst,b,n,s):
        need(s is self.stream,'fill stream')
        if self.state=='idle':
            need(dst.value==self.out.value and b==150 and n.value==u.STRIDE,'full initial fill')
            self.gpu.fill(b)
            self.state='bounds'
            return
        need(self.state=='bounds' and b==self.masks[self.pos()] and dst.value==self.base and
             n.value==fast.BODY,'expected marker')
        self.body.fill(b)
        self.state='masked'
    def copy_mask(self,dst,src,n,s):
        need(self.state=='bounds' and dst.value==self.base and s is self.stream and n.value==fast.BODY,'mask destination')
        data=self.panel[src.value][1]
        need(self.pos()==(0,1) and src.value==self.allocations[-1] and type(self.masks[self.pos()]) is dict,'mask input')
        self.body[:]=data
        self.state='masked'
    def launch(self,fn,gx,gy,gz,bx,by,bz,sm,stream,ptr,extra):
        r=self.row();i,n=self.pos()
        need(self.state=='begin' and self.tagged==(r['phase']=='profiled') and fn is self.fs[r['tag']]
             and (gx,gy,gz,bx,by,bz,sm)==(r['grid'],1,1,r['nt'],1,1,0)
             and stream is self.stream and extra is None,'launch')
        v=[k.from_address(p).value for k,p in zip([u.U]*3+[u.J],ptr,strict=True)]
        need(v==self.allocations[1+2*i:3+2*i]+[self.base,n],'binary inputs')
        y=fast.flat(self.inputs[i][2 if self.k==97 and n>1 else 1])
        if self.n<2 or self.n%173==0:need(np.all(y!=self.body),'device prefill')
        if self.fault=='write':
            self.body[:2]=y[:2];self.body[3:]=y[3:]
        else:self.body[:]=y
        self.state='launched'
    def driver(self,f,*args):
        if f=='cuMemsetD8Async':self.reset(*args)
        elif f=='cuCtxGetCurrent':self.cu(f,*args)
        elif f=='cuOccupancyMaxActiveBlocksPerMultiprocessor':
            tag=next(k for k,v in self.fs.items() if v is args[1])
            self.occupancy(args[0],tag,*args[2:])
        elif f=='cuMemcpyHtoD_v2':self.upload(*args)
        elif f=='cuMemcpyDtoH_v2':self.read(*args)
        elif f=='cuMemcpyDtoDAsync_v2':self.copy_mask(*args)
        elif f=='cuStreamSynchronize':
            need(args==(self.stream,) and self.state in ('masked','stop'),'sync')
            self.sync+=1
            self.state='ready' if self.state=='masked' else 'done'
        elif f=='cuEventRecord':
            left=self.state=='ready'
            need((left or self.state=='launched') and args==(self.left if left else self.right,self.stream),'event')
            self.state='begin' if left else 'stop'
        elif f=='cuLaunchKernel':self.launch(*args)
        elif f=='cuEventElapsedTime':
            need(self.state=='done' and args[1:]==(self.left,self.right) and not self.tagged,'clock')
            args[0]._obj.value=self.row()['event_ns']/1e6
            self.events_checked+=1
            self.state='timed'
        else:raise ValueError('unexpected operation')
    def execute(self,doc,data):
        n=len(self.z['rows'])
        with ExitStack() as es:
            for obj,k in [(u,'clock'),(t.draw,'tick'),(t.screen,'tick'),(c,'now')]:
                es.enter_context(patch.object(obj,k,self.time.__next__))
            es.enter_context(patch.object(u,'card',self.card))
            result=self.invoke(doc,data)
        need(self.n==n==self.events_checked and self.guard_index==1+2*n and self.sync==2*n and
             self.state=='idle' and next(self.time,None) is None,'completion')
        need(len(self.reads)==len(self.input_vec) and set(self.reads.values())=={2},'verified inputs')
        need(result==view.transfer_counts(self.k,n),'transfers')
        for key,val in doc.items():
            if key!='complete':need(enc(val)==enc(self.z[key]),'unexpected '+key)
        return result
def main(folder):
    q,files,reports,cases=parent_inputs()
    order=[];words=0;launched=0;fails=0;copied=0
    for k in TAGS:
        z=cases[k]
        rows=ins.build(k,folder,q);masks=ins.verify(q,k,rows)
        def check(fault):
            data=dict(plans=q,profiler=(None,None,z.get('host_sizes')),images=None,buffers={k:rows},masks={k:masks})
            doc=run.create(k,data,{x:files[x] for x in order},{x:reports[x] for x in order})
            machine=Machine(k,z,rows,masks,fault)
            return machine.execute(doc,data)
        for v,why in [('panel','input readback'),('edge','bound'),('write','result'),('receive','result')]:
            try:check(v)
            except (RuntimeError,AssertionError,ValueError) as e:
                need(why in str(e).lower(),'wrong failure: '+str(e))
                fails+=1
            else:raise AssertionError('missed '+v)
        counts=check(None)
        order.append(k);words+=reports[k]['words'];launched+=counts['results'];copied+=counts['bytes_received']
        print('CPU emulation',k,counts['results'],counts['pattern'],flush=True)
    need(launched==10224 and copied==launched*u.STRIDE and words==launched*4177920 and fails==20,'complete')
    print('Host paths',launched,'words',words,'bytes',copied,'faults',fails,'No measurement')
if __name__=='__main__':
    need(len(sys.argv)==2,'local host reference folder')
    main(Path(sys.argv[1]).resolve(strict=True))
