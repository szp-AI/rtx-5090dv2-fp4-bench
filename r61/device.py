"""One supervised sparse FP4 screening run for Windows x64.
No process control, Internet calls, configuration changes or time-based background jobs.
Compilation and reference generation alone do not create a CUDA context.
"""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as clock,sleep
import json,ctypes as c,argparse,os,sys,gzip
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import protocol as p,preflight,observer
from protocol import need,sha
P,S,U,J,I,F=c.c_void_p,c.c_char_p,c.c_size_t,c.c_uint,c.c_int,c.c_float
ref=c.byref
PAD=16384
STRIDE=PAD*2+p.WORDS*4
def card(es,arms,bins,home):
    need(sys.platform=='win32' and c.sizeof(P)==8,'Windows x64')
    dll=c.WinDLL(str(home/'nvcuda.dll'))
    def cu(n,*args):
        rc=getattr(dll,n)(*args)
        need(rc==0,n+' code '+str(rc))
    cu('cuInit',0)
    n=I();cu('cuDeviceGetCount',ref(n));need(n.value==1,'one card')
    for k,w in [(16,170),(75,12),(76,0),(10,32),(39,1536)]:
        cu('cuDeviceGetAttribute',ref(n),k,0);need(n.value==w,'device')
    ctx=P();cu('cuDevicePrimaryCtxRetain',ref(ctx),0)
    es.callback(cu,'cuDevicePrimaryCtxRelease_v2',0)
    cu('cuCtxSetCurrent',ctx);es.callback(cu,'cuCtxSetCurrent',P())
    stream=P();cu('cuStreamCreate',ref(stream),1)
    es.callback(cu,'cuStreamDestroy_v2',stream)
    start=P();end=P()
    for ev in [start,end]:
        cu('cuEventCreate',ref(ev),0);es.callback(cu,'cuEventDestroy_v2',ev)
    fs={};caps={}
    for k,g in arms.items():
        need(sha(bins[k])==g['image'],'module')
        mod,fn=P(),P()
        cu('cuModuleLoadData',ref(mod),S(bins[k]))
        es.callback(cu,'cuModuleUnload',mod)
        cu('cuModuleGetFunction',ref(fn),mod,b'orbit')
        cu('cuFuncGetAttribute',ref(n),4,fn);need(n.value==g['reg'],'register count')
        cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',ref(n),fn,g['nt'],U(0))
        need(0<n.value and n.value*g['nt']<=1536,'capacity')
        fs[k]=fn;caps[k]=n.value
    free,total=U(),U();cu('cuMemGetInfo_v2',ref(free),ref(total))
    need(free.value>=2*2**30,'memory headroom')
    def alloc(size):
        m=U();cu('cuMemAlloc_v2',ref(m),U(size));es.callback(cu,'cuMemFree_v2',m)
        return m
    return cu,stream,start,end,fs,caps,alloc
class Work:
    def __init__(self,es,watch,doc,arms,images,buffers):
        import numpy as np
        self.np=np
        self.watch=watch;self.doc=doc;self.arms=arms
        self.cu,self.stream,self.start,self.stop,self.fs,caps,alloc=card(es,arms,images,watch.q.SYS)
        doc['device_capacity']=caps
        self.out=alloc(4*STRIDE)
        self.host=np.empty(STRIDE,'u1')
        self.ins=[];self.gold=[]
        for z,(ab,y,n) in enumerate(buffers):
            resident=[]
            for x in ab:
                m=alloc(x.nbytes)
                self.cu('cuMemcpyHtoD_v2',m,P(x.ctypes.data),U(x.nbytes))
                check=np.empty_like(x)
                self.cu('cuMemcpyDtoH_v2',P(check.ctypes.data),m,U(check.nbytes))
                need(np.array_equal(x,check),'upload')
                resident.append(m)
            need(y.nbytes==4*p.WORDS and n==(1 if z==0 else p.FULL),'output')
            self.gold.append(y.view('<u4').reshape(-1))
            self.ins.append([resident+[U(self.out.value+PAD+i*STRIDE),J(n)] for i in range(4)])
        watch.guard(True)
    def run(self,mode,index,side,tag,count):
        np=self.np;cu=self.cu
        key=p.actual(tag);fn=self.fs[key];g=self.arms[key]
        need(0<=index<len(self.gold) and count in (1,4),'batch')
        z=self.watch.t0
        include_start=clock()-z
        self.watch.guard()
        need(include_start<100*10**9,'trial ceiling')
        argv=[(P*4)(*(c.addressof(v) for v in args)) for args in self.ins[index]]
        cu('cuMemsetD8Async',self.out,0x96,U(count*STRIDE),self.stream)
        cu('cuStreamSynchronize',self.stream)
        begin=clock()-z
        cu('cuEventRecord',self.start,self.stream)
        for i in range(count):
            cu('cuLaunchKernel',fn,g['grid'],1,1,g['nt'],1,1,0,self.stream,argv[i],None)
        cu('cuEventRecord',self.stop,self.stream)
        cu('cuStreamSynchronize',self.stream)
        end=clock()-z
        ms=F();cu('cuEventElapsedTime',ref(ms),self.start,self.stop)
        event=round(ms.value*1e6)
        need(0<event<1_200_000_000 and 0<end-begin<1_400_000_000,'timing')
        self.watch.guard()
        a=self.host
        for i in range(count):
            cu('cuMemcpyDtoH_v2',P(a.ctypes.data),U(self.out.value+STRIDE*i),U(STRIDE))
            need((a[:PAD]==0x96).all() and (a[-PAD:]==0x96).all(),'boundary')
            need(np.array_equal(a[PAD:-PAD].view('<u4'),self.gold[index]),'FP32 result')
        checked=clock()-z
        return dict(phase=mode,index=index,side=side,tag=tag,count=count,include_start=include_start,
             begin_ns=begin,end_ns=end,checked_ns=checked,event_ns=event,wall_ns=end-begin,
             words=p.WORDS*count,errors=0,boundaries=True)
def protocol(plan,work,doc):
    pick=None
    for mode,index,side,tag,count in plan['schedule']:
        if mode=='holdout' and pick is None:
            pick=p.choose(doc['rows'],plan['arms'])
            doc['winner']=pick
            print('PICK',pick,flush=True)
        if tag=='pick':tag=pick
        doc['rows'].append(work.run(mode,index,side,tag,count))
    doc['summary']=p.result(doc['rows'],pick)
def run_measured(plan,bins,inputs,doc,quiet,eng):
    with ExitStack() as observers:
        watch=observer.Monitor(observers,doc,quiet,eng)
        try:
            watch.ready()
            try:
                with ExitStack() as es:
                    work=Work(es,watch,doc,plan['arms'],bins,inputs)
                    try:protocol(plan,work,doc)
                    finally:
                        watch.guard(True)
                        doc['final_check']=True
                    need(doc['seen'],'own context not seen')
            finally:
                watch.guard(True)
                doc['after_release']=True
        finally:
            doc['end_ns']=clock()-watch.t0
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('compiler',type=Path);a.add_argument('reference',type=Path)
    m=a.add_mutually_exclusive_group(required=True)
    m.add_argument('--host',action='store_true')
    m.add_argument('--device',type=Path)
    a.add_argument('--wait',type=int,default=125)
    args=a.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and 15<=args.wait<=240,'python -I -B and finite wait')
    receipt=root/'host.json'
    p.locked(receipt,p.RECEIPT)
    plan,data=preflight.replay(args.reference.resolve(),receipt)
    images=preflight.compile_set(args.compiler.resolve(),plan['arms'])
    quiet,eng=observer.dependencies()
    need(STRIDE==16744448 and PAD==16384 and c.sizeof(observer.Client)==24,'ABI')
    print('HOST 10 IMAGES 9 INPUTS 100 BATCHES',flush=True)
    if args.host:return
    target=args.device.resolve()
    target.mkdir()
    doc=dict(input_contract=sha(receipt.read_bytes()),complete=False,rows=[],code={k:sha((root/k).read_bytes())
        for k in ['protocol.py','preflight.py','observer.py','device.py']})
    try:
        print('READY FOR IDLE DEVICE',flush=True)
        timeout=clock()+args.wait*10**9
        while quiet.competing():
            need(clock()<timeout,'busy timeout')
            sleep(.5)
        sleep(1.5)
        run_measured(plan,images,data,doc,quiet,eng)
        doc['complete']=True
    except BaseException as ex:
        doc['exception_type']=type(ex).__name__
        raise
    finally:
        print('CLOSED',len(doc['rows']),'batches',flush=True)
        raw=json.dumps(doc,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')
        with (target/'measured.json.gz').open('xb') as f:f.write(gzip.compress(raw,mtime=0))
    print('FINISHED',doc['winner'],flush=True)
if __name__=='__main__':main()
