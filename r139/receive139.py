"""Use original kernel launchers with checked input copies, full inverse host prefill and independent device seeds."""
from pathlib import Path
import sys,ctypes as ct
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base139 import need,sha,fast,u
from inputs139 import seed
def transfer_counts(k,m):
    n=16 if k==97 else 9
    extra=int(k in (83,'matched','drawn'))
    multi=24*extra
    return dict(panel_loads=2*n,panel_checks=4*n,marker_loads=extra,marker_checks=2*extra,
                d8=m-multi,pattern=multi,results=m,bytes_received=m*fast.STRIDE)
def verify(np,raw,key,sample):
    got=np.empty_like(sample)
    fast.prefill(np,got,sample,0)
    raw('cuMemcpyDtoH_v2',u.P(got.ctypes.data),key,u.U(sample.nbytes))
    need(np.array_equal(fast.flat(got),fast.flat(sample)),'input readback')
    return got
class Checked:
    def __init__(self,stack,watch,doc,arms,images,buffers,epoch,k,masks):
        import numpy as np
        self.np=np
        self.watch=watch;self.doc=doc;self.arms=arms
        self.raw,self.stream,self.start,self.stop,self.fs,caps,alloc=u.card(stack,arms,images,watch.q.SYS)
        epoch.mark(False)
        doc['device_capacity']=caps
        self.out=alloc(4*fast.STRIDE)
        self.host=np.empty(fast.STRIDE,'u1')
        self.body=u.U(self.out.value+fast.PAD)
        self.k=k;self.masks=masks;self.ins=[];self.gold=[];self.inputs=buffers
        self.fills={};self.state='idle'
        self.counts=dict.fromkeys(transfer_counts(k,0),0)
        def load(x,group):
            addr=alloc(x.nbytes)
            self.raw('cuMemcpyHtoD_v2',addr,u.P(x.ctypes.data),u.U(x.nbytes))
            self.counts[group+'_loads']+=1
            verify(np,self.raw,addr,x)
            self.counts[group+'_checks']+=1
            return addr
        for i,(xy,y,r) in enumerate(buffers):
            need(len(xy)==2 and y.nbytes==fast.BODY,'geometry')
            n=1 if k==97 else r
            self.gold.append(y.view('<u4').reshape(-1))
            base=[load(x,'panel') for x in xy]
            self.ins.append([base+[u.U(self.body.value+j*fast.STRIDE),u.J(n)] for j in range(4)])
        for pair,selected in masks.items():
            if type(selected) is int:
                need(selected in (118,123),'device fill')
                continue
            image=seed(selected['patches'])
            need(sha(memoryview(image))==selected['digest'] and pair==(0,1) and
                 k in (83,'matched','drawn'),'special layout')
            self.fills[pair]=(load(image,'marker'),image)
        watch.guard(True)
    def choose(self,i,tag,grid,nt,n):
        need(self.state=='idle' and (i,n) in self.masks,'selection')
        self.expected=(i,tag,grid,nt,n)
        self.state='chosen'
        if self.k==97:
            self.gold[i]=self.inputs[i][1 if n==1 else 2].view('<u4').reshape(-1)
            self.ins[i][0][3]=u.J(n)
            self.arms[tag].update(grid=grid,nt=nt)
        need(self.ins[i][0][3].value==n,'loop count')
    def cu(self,f,*v):
        if f in ('cuOccupancyMaxActiveBlocksPerMultiprocessor','cuCtxGetCurrent'):
            need(self.state=='idle','capability time')
            return self.raw(f,*v)
        if f=='cuMemsetD8Async':
            out,fill,n,s=v
            need(self.state=='chosen' and out is self.out and fill==0x96 and n.value==fast.STRIDE and s is self.stream,
                 'reset range')
            self.raw(f,*v)
            i,_,_,_,r=self.expected
            if (i,r) in self.fills:
                x=self.fills[i,r][0]
                self.raw('cuMemcpyDtoDAsync_v2',self.body,x,u.U(fast.BODY),self.stream)
                self.counts['pattern']+=1
            else:
                self.raw(f,self.body,self.masks[i,r],u.U(fast.BODY),self.stream)
                self.counts['d8']+=1
            self.state='prepared'
            return
        if f=='cuMemcpyDtoH_v2':
            dst,src,n=v
            need(self.state=='complete' and dst.value==self.host.ctypes.data and src.value==self.out.value and
                 n.value==fast.STRIDE,'one output per selection')
            fast.prefill(self.np,self.host,self.gold[self.expected[0]])
            self.raw(f,*v)
            self.counts['results']+=1
            self.counts['bytes_received']+=n.value
            self.state='idle'
            return
        need(f in ('cuLaunchKernel','cuStreamSynchronize','cuEventRecord','cuEventElapsedTime'),'driver operation')
        if f=='cuLaunchKernel':
            i,t,g,n,_=self.expected
            fn,gx,gy,gz,bx,by,bz,sz,s,argv,extra=v
            need(self.state=='started' and fn is self.fs[t] and (gx,gy,gz,bx,by,bz,sz)==(g,1,1,n,1,1,0) and
                 s is self.stream and extra is None and list(argv)==[ct.addressof(x) for x in self.ins[i][0]],'one launch')
            self.state='launched'
        elif f=='cuEventRecord':
            ev,s=v
            need(s is self.stream and ((ev is self.start and self.state=='clear') or
                (ev is self.stop and self.state=='launched')),'event order')
            self.state='started' if ev is self.start else 'stopped'
        elif f=='cuStreamSynchronize':
            need(v==(self.stream,) and self.state in ('prepared','stopped'),'stream order')
            self.state='clear' if self.state=='prepared' else 'done'
        else:
            need(self.state=='done' and v[1:]==(self.start,self.stop),'timing pair')
            self.state='complete'
        return self.raw(f,*v)
    def finish(self):
        need(self.state=='idle','pending task')
        for i,(xy,_,_) in enumerate(self.inputs):
            for buf,ptr in zip(xy,self.ins[i][0][:2],strict=True):
                y=verify(self.np,self.raw,ptr,buf)
                self.counts['panel_checks']+=1
                if self.k==97:self.doc['input_readback'].append(sha(memoryview(y)))
        if self.k!=97:self.doc['verified_inputs']=len(self.inputs)*2
        for ptr,image in self.fills.values():
            verify(self.np,self.raw,ptr,image)
            self.counts['marker_checks']+=1
        need(self.counts==transfer_counts(self.k,len(self.doc['rows'])),'all transfers')
        return self.counts
