"""Add a disjoint host prefill before every return and a finite device seed before clears."""
from inputs118 import need,digest,WORDS
PAD=16384
BODY=4*WORDS
STRIDE=BODY+2*PAD
def view(a):
    need(a.flags.c_contiguous,'contiguous bytes')
    return a.reshape(-1).view('u1')
def prefill(np,host,expected,pad=PAD):
    x=view(host)
    y=view(expected)
    need(x.flags.writeable and x.size==2*pad+y.size and not np.shares_memory(x,y),'disjoint return')
    x[:pad].fill(0x69)
    x[pad+len(y):].fill(0x69)
    np.bitwise_not(y,out=x[pad:pad+len(y)])
def post(np,raw,ptr,source):
    import device as u
    dst=np.empty_like(source)
    prefill(np,dst,source,0)
    raw('cuMemcpyDtoH_v2',u.P(dst.ctypes.data),ptr,u.U(dst.nbytes))
    need(np.array_equal(view(dst),view(source)),'input bytes')
    return dst
def start(np,raw,alloc,x):
    import device as u
    m=alloc(x.nbytes)
    raw('cuMemcpyHtoD_v2',m,u.P(x.ctypes.data),u.U(x.nbytes))
    post(np,raw,m,x)
    return m
def counters():
    return {k:0 for k in ['loaded','returned','seeded','kept','starts','results','inputs_after','c_after']}
class Index:
    def __init__(self,work):
        self.work=work
    def __getitem__(self,i):
        w=self.work
        need(type(i) is int and i in w.rows,'input selection')
        if w.cursor is not None:
            need(w.cursor==i and w.case is not None and w.case[0]==i,'changed during argument assembly')
            return w.rows[i]
        if w.numeric:
            need(w.case is not None and w.case[0]==i,'proof index')
        else:
            need(w.case is None,'profile index')
            w.expect(i,w.gold[i],None,False)
        w.cursor=i
        return w.rows[i]
class Receiver:
    """All launches, event calls and intermediate R113 transfers go to the original checked driver."""
    def expect(self,i,gold,initial,keep):
        need(self.cursor is None and self.case is None and not (keep and initial is not None),'pending result')
        need(gold.nbytes==BODY and (initial is None or initial.nbytes==BODY),'target length')
        self.case=(i,gold,initial,keep)
        self.phase='compute' if keep else 'fill'
        if keep:self.stats['kept']+=1
    def transfer(self,f,a):
        import device as u
        i,final,seed,keep=self.case
        need(i==self.cursor,'active index')
        if f=='cuMemsetD8Async':
            need(self.phase=='fill' and not keep and a[0] is self.out and a[1]==0x96 and
                a[2].value==STRIDE and a[3] is self.stream,'output reset')
            self.raw(f,*a)
            self.raw(f,u.U(self.out.value+PAD),0x70,u.U(BODY),self.stream)
            self.stats['seeded']+=1
            self.phase='initial' if seed is not None else 'compute'
        elif f=='cuMemcpyHtoD_v2':
            need(self.phase=='initial' and a[0].value==self.out.value+PAD and a[1].value==seed.ctypes.data
                and a[2].value==BODY,'initial upload')
            self.raw(f,*a)
            self.phase='seed_return'
            self.stats['starts']+=1
        else:
            need(f=='cuMemcpyDtoH_v2' and a[0].value==self.host.ctypes.data and a[1] is self.out and
                a[2].value==STRIDE and self.phase in ('compute','seed_return'),'output transfer')
            before=self.phase=='seed_return'
            target=seed if before else final
            prefill(self.np,self.host,target)
            self.raw(f,*a)
            if before:
                self.phase='compute'
                self.stats['c_after']+=1
            else:
                self.stats['results']+=1
                self.phase='done'
                self.case=None
                self.cursor=None
    def cu(self,f,*a):
        if f in ('cuMemsetD8Async','cuMemcpyHtoD_v2','cuMemcpyDtoH_v2'):
            return self.transfer(f,a)
        return self.raw(f,*a)
    def __init__(self,es,watch,doc,arms,images,buffers,epoch,number):
        import device as u,numpy as np
        need(u.STRIDE==STRIDE and u.PAD==PAD and number in (105,106,113,116),'layout')
        self.np=np
        self.numeric=number in (105,116)
        self.watch=watch;self.doc=doc;self.arms=arms
        self.raw,self.stream,self.start,self.stop,self.fs,caps,alloc=u.card(es,arms,images,watch.q.SYS)
        epoch.mark(False)
        doc['device_capacity']=caps
        self.out=alloc(4*STRIDE)
        self.host=np.empty(STRIDE,'u1')
        self.stats=counters()
        self.case=None;self.cursor=None;self.gold={};self.rows={}
        self.ins=Index(self)
        self.lo=44 if number==116 else 0
        self.buffers=buffers[self.lo:]
        need(len(self.buffers)=={105:44,116:28,106:9,113:9}[number],'input count')
        for i,(ab,y,n) in enumerate(self.buffers,start=self.lo):
            need(len(ab)==2 and y.nbytes==BODY and n==(32768 if i else 1),'buffer shape')
            src=[start(np,self.raw,alloc,x) for x in ab]
            self.stats['loaded']+=len(src)
            self.stats['returned']+=len(src)
            self.gold[i]=y.view('<u4').reshape(-1)
            self.rows[i]=[src+[u.U(self.out.value+PAD+j*STRIDE),u.J(n)] for j in range(4)]
        # R113 allocates another host page. Its one forced setup sample follows that allocation.
        if number!=113:watch.guard(True)
    def finish(self):
        need(self.case is None and self.cursor is None and self.stats['results']==len(self.doc['rows']),'pending transfer')
        for i,(ab,_,_) in enumerate(self.buffers,start=self.lo):
            for x,ptr in zip(ab,self.rows[i][0][:2],strict=True):
                v=post(self.np,self.raw,ptr,x)
                self.stats['inputs_after']+=1
                if self.numeric:self.doc['input_readback'].append(digest(memoryview(v)))
        if not self.numeric:self.doc['verified_inputs']=self.stats['inputs_after']
        return self.stats
