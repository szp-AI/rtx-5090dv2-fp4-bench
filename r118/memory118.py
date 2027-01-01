"""CPU-only receiver exercises. All test records stay in memory. No measured throughput."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick
from unittest.mock import patch
from types import SimpleNamespace as Box
import gc
import ctypes as c,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import inputs118 as h,receiver118 as rx
from inputs118 import need,p,proof,WORDS
import memory105 as old,memory113 as host,device as u,numpy as np
class Local:
    def __init__(self,number,source,spec):
        self.number=number
        if number in (105,116):
            self.model=old.Memory(spec,source)
            self.data=source[0]
        else:
            self.model=host.Host(spec,source)
            self.data=source
        self.q=Box(SYS=None)
        self.source={}
        self.indices={}
        self.ready=False;self.allocation=0
        self.boundaries=[];self.guard_calls=[]
        self.t0=tick()
        self.skips=None
        self.original=proof.params
        self.start=44 if number==116 else 0
    def card(self,stack,arms,images,home):
        need(home is None and images is None and not self.ready,'test driver')
        self.ready=True
        w=self.model
        caps={k:v['grid']//170 for k,v in arms.items()}
        return self.call,w.stream,w.start,w.stop,w.fs,caps,self.alloc
    def alloc(self,n):
        self.allocation+=1
        if self.allocation==1:
            need(n==4*u.STRIDE,'output allocation')
            return self.model.out
        i,j=divmod(self.allocation-2,2)
        i+=self.start
        x=self.data[i][0][j]
        need(x.nbytes==n,'input allocation')
        code=100+100*j+i
        self.indices[code]=x
        return u.U(code)
    def guard(self,force=False):
        need(not self.model.seen,'open event')
        self.guard_calls.append(force)
    def mark(self,last):
        need(self.ready and type(last) is bool and int(last)==len(self.boundaries),'mock identity order')
        self.boundaries.append(last)
    def args(self,w,i,items):
        v=self.original(w,i,items)
        self.model.slots={c.addressof(x):x for cells,_ in v for x in cells}
        self.model.record.clear()
        if hasattr(self.model,'offsets'):self.model.offsets.clear()
        return v
    def call(self,f,*args):
        w=self.model
        if f=='cuMemsetD8Async' and args[1]==0x70:
            need(args[0].value==w.out.value+u.PAD and args[2].value==rx.BODY and
                args[3] is w.stream and np.all(w.bank==0x96),'independent body fill')
            w.bank[u.PAD:-u.PAD].fill(0x70)
            return
        if f=='cuMemcpyHtoD_v2' and args[0].value in self.indices:
            dst,src,n=args
            x=self.indices[dst.value]
            need(src.value==x.ctypes.data and n.value==x.nbytes,'input source')
            self.source[dst.value]=x.copy()
            return
        if f=='cuMemcpyDtoH_v2':
            dst,src,n=args
            if src.value in self.indices:
                x=self.source[src.value]
                need(x.nbytes==n.value and n.value in (18360,12533760),'input length')
                a=np.ctypeslib.as_array((c.c_ubyte*n.value).from_address(dst.value))
                need(not np.shares_memory(a,x) and np.all(a==np.bitwise_not(rx.view(x))),'input prefill')
                a[:]=rx.view(x)
                if self.skips=='input':a[-1]^=255
                return
            need(dst.value==self.work.host.ctypes.data and n.value==u.STRIDE and src is w.out,'output length')
            w.host=self.work.host
            before=self.work.phase=='seed_return'
            skip=self.skips
            if w.fault is None:need(np.all(w.host==np.bitwise_not(w.bank)),'all return bytes reset')
            if isinstance(skip,tuple) and skip[0]==before:
                i=skip[1]
                w.host[:i]=w.bank[:i]
                j=i+(skip[2] if len(skip)==3 else 1)
                w.host[j:]=w.bank[j:]
                return
        w.cu(f,*args)
    def open(self,stack,spec,doc):
        stack.enter_context(patch.object(u,'card',self.card))
        stack.enter_context(patch.object(proof,'params',self.args))
        self.work=rx.Receiver(stack,self,doc,spec['arms'],None,self.data,self,self.number)
        return self.work
    def close(self,doc):
        self.mark(True)
        need(self.boundaries==[False,True] and self.guard_calls==[True]+[False]*(2*len(doc['rows'])),'observation count')
def failure(fn,*args):
    try:fn(*args)
    except ValueError as exc:
        need(str(exc) in ('C upload','guard words','FP32 mismatch','input bytes','result','bounds','partial result or guard'),'different failure '+str(exc))
        return 1
    raise ValueError('missing rejection')
def one(w,q,inputs,r,prior=None):
    i=r[1];state=r[6]
    labels=inputs[-1]
    seed=labels[1] if state=='plus' else labels[-1] if state=='minus' else None
    v=proof.reference(r,inputs,prior)
    w.expect(i,v,seed,state=='keep')
    return proof.one(w,q,inputs,prior,r)
def number(k,x,batch=None,inject=True):
    q,z,b,v=x
    source=z if k==105 else v
    rows=q['cases'] if k==105 else b['rows']
    model=Local(k,source,q)
    tests=0
    selections=set()
    sample=[]
    for j,row in enumerate(rows):
        key=row[0],row[3],row[4],row[6]
        if key not in selections or row[0]=='mixed' or (k==105 and j==134):
            sample.append(row)
            selections.add(key)
    if batch is not None:
        sample=batch
        need(sample and sample[0][6]!='keep','batch boundary')
    doc={'rows':[],'input_readback':[]}
    with ExitStack() as stack:
        w=model.open(stack,q,doc)
        end=0;prior=None
        for r in sample:
            item,prior=one(w,q,source,r,prior)
            end=h.verify105.check_row(q,item,r,end)
            doc['rows'].append(item)
            need(model.model.record==p.sequence(q,r),'launch arguments')
        stats=w.finish()
        model.close(doc)
        need(stats['results']==len(sample) and stats['starts']==stats['c_after']==sum(row[6] in ('plus','minus') for row in sample),'signed inputs')
        need(doc['input_readback']==[v for item in (q if k==105 else b)['inputs'] for v in item],'input hashes')
        if not inject:
            return len(sample),sum(v['launches'] for v in doc['rows'])
        model.skips='input'
        tests+=failure(rx.post,np,w.raw,w.rows[model.start][0][0],source[0][model.start][0][0])
        signed=rows[134] if k==105 else next(row for row in rows if row[6]=='minus')
        if k==105:
            before=rx.view(proof.reference(rows[133],source,None))
            after=rx.view(source[-1][-1])
            need(signed[6]=='minus' and list(4*np.flatnonzero(before.view('<u4')==after.view('<u4')))
                ==[8356212,8356296],'previous result and initial C')
            for off in (8356212,8356296):
                legacy=before.copy()
                legacy[:off]=after[:off]
                legacy[off+4:]=after[off+4:]
                need(np.array_equal(legacy,after),'unprotected whole-word example')
                w.host[u.PAD:-u.PAD]=before
                model.skips=(True,u.PAD+off,4)
                tests+=failure(one,w,q,source,signed)
                w.case=w.cursor=None
                w.phase='failed'
        for initial in [False,True]:
            for point in [0,u.PAD-1,u.PAD,u.PAD+8356212,u.PAD+8356215,u.STRIDE-u.PAD-1,u.STRIDE-u.PAD,u.STRIDE-1]:
                model.skips=(initial,point)
                tests+=failure(one,w,q,source,signed)
                w.case=w.cursor=None
                w.phase='failed'
        model.skips=None
        model.model.fault='reset'
        tests+=failure(one,w,q,source,signed)
    print('R'+str(k),'CPU-only rows',len(sample),'launches',sum(v['launches'] for v in doc['rows']),'rejected',tests,flush=True)
def exhaustive(k,x):
    rows=x[0]['cases'] if k==105 else x[2]['rows']
    i=n=launches=0
    while i<len(rows):
        j=min(len(rows),i+240)
        while j<len(rows) and rows[j][6]=='keep':j+=1
        count,total=number(k,x,rows[i:j],False)
        n+=count;launches+=total;i=j;gc.collect()
        print('CPU batch',k,i,launches,flush=True)
    need((n,launches)==((1543,4631) if k==105 else (535,535)),'whole sequence')
def profile(k,folder,full):
    runner,study=h.screens()[k]
    _,a,refs=host.source(folder)
    spec=runner.p.schema()
    model=Local(k,a,spec);doc={'rows':[]}
    with ExitStack() as stack:
        w=model.open(stack,spec,doc)
        if k==113:
            h.t.buf.program(w,stack,refs)
            w.watch.guard(True)
        for i in (range(9) if full else [0,3,8]):
            for j,key in enumerate(runner.p.TAGS):
                model.model.profile=i==8
                if i==8:
                    runner.launch(w,doc,'profiled',i,j,key,model.model.push,model.model.pop)
                else:
                    runner.launch(w,doc,'plain',i,j,key)
                need(model.model.record==runner.p.sequence(i,key),'launch sequence')
                if k==113:
                    expected=[] if not i or key in runner.p.BASE else host.t.schedule(runner.p.FOLD[key],(i-3)%30)
                    need(model.model.offsets==expected,'prefix copy addresses')
        stats=w.finish()
        model.close(doc)
        need(stats['seeded']==stats['results']==len(doc['rows']) and stats['inputs_after']==18,'return totals')
        model.model.profile=False
        model.skips=(False,u.PAD+1)
        n=failure(runner.launch,w,doc,'plain',3,1,'q0')
        if k==113:
            model.skips=None;model.model.fault='missing'
            n+=failure(runner.launch,w,doc,'plain',3,1,'tap3')
    print('R'+str(k),'CPU-only profile dispatch',len(doc['rows']),'launches',sum(v['launches'] for v in doc['rows']),'rejected',n,flush=True)
def test(folder,full):
    x=h.proof_inputs()
    number(105,x)
    number(116,x)
    if full:
        for k in [105,116]:exhaustive(k,x)
    del x
    gc.collect()
    for k in [106,113]:profile(k,folder,full)
if __name__=='__main__':
    need(sys.argv[2:] in ([],['--all']) and len(sys.argv)>1 and sys.flags.isolated and sys.dont_write_bytecode,'local reference path')
    test(Path(sys.argv[1]).resolve(strict=True),len(sys.argv)==3)
