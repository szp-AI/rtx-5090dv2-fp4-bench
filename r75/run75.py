"""Supervised fixed order trial with or without paired per-warp timing."""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
import sys,ctypes as c,argparse,gzip,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scheme75 as a,build75,audit75,form67,trial67,paired75
from scheme75 import WORDS,STRIDE,encoded,digest,need
from record75 import LENGTH,PAD,pack

class Experiment(trial67.Experiment):
    def __init__(self,scope,guard,doc,programs,images,mat):
        super().__init__(scope,guard,doc,programs,images,mat)
        u=self.u
        self.buffer=u.U()
        self.cu('cuMemAlloc_v2',c.byref(self.buffer),u.U(LENGTH))
        scope.callback(self.cu,'cuMemFree_v2',self.buffer)
        self.trace=self.np.empty(LENGTH,'u1')
        caps={}
        for key in ('dynamic','paired'):
            by={}
            for w in a.WIDTHS:
                n=u.I()
                self.cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',c.byref(n),self.func[key],32*w,u.U(0))
                by[str(w)]=int(n.value)
            caps[key]=by
        doc['probe_capacity']=caps
        audit75.capacity(doc,programs)
        scope.callback(self.cu,'cuStreamSynchronize',self.stream)
    def batch(self,phase,index,side,pos,tag):
        u=self.u;cu=self.cu
        key,num,grid,w,mode=a.spec(tag);fn=self.func[key]
        origin=self.guard.t0
        begin=tick()-origin
        need(begin<115*10**9,'time budget')
        self.guard.guard()
        params=self.args[index][:num]
        if key!='q0':
            params=[params[0]+[u.U(self.buffer.value+PAD if mode>=2 else 0)]]
            if key=='paired':params[0].append(u.J(mode))
        argv=[(u.P*len(args))(*(c.addressof(v) for v in args)) for args in params]
        cu('cuMemsetD8Async',self.buffer,0x96,u.U(LENGTH),self.stream)
        cu('cuMemsetD8Async',self.out,0x96,u.U(4*STRIDE),self.stream)
        cu('cuStreamSynchronize',self.stream)
        k0=tick()-origin
        cu('cuEventRecord',self.start,self.stream)
        for arg in argv:
            cu('cuLaunchKernel',fn,grid,1,1,w*32,1,1,0,self.stream,arg,None)
        cu('cuEventRecord',self.stop,self.stream)
        cu('cuStreamSynchronize',self.stream)
        k1=tick()-origin
        ms=u.F()
        cu('cuEventElapsedTime',c.byref(ms),self.start,self.stop)
        event=round(ms.value*10**6)
        need(0<event<1200*10**6 and 0<k1-k0<1400*10**6 and 999*event<=1000*(k1-k0)+2000000,'clock')
        self.guard.guard()
        cu('cuMemcpyDtoH_v2',u.P(self.actual.ctypes.data),self.out,u.U(4*STRIDE))
        self.compare(index)
        cu('cuMemcpyDtoH_v2',u.P(self.trace.ctypes.data),self.buffer,u.U(LENGTH))
        marks=pack(self.np,self.trace,key,w,mode,event,k1-k0)
        stop=tick()-origin
        return dict(phase=phase,index=index,side=side,pos=pos,tag=tag,count=4,launches=num,grid=grid,
            mode=mode,warps=w,markers=marks,include_start=begin,begin_ns=k0,end_ns=k1,checked_ns=stop,wall_ns=k1-k0,
            event_ns=event,with_checks_ns=stop-begin,words=4*WORDS,errors=0,boundaries=True)

def acquire(doc,recipe,details,code,mat):
    import observer,clients
    quiet,eng=observer.dependencies()
    clients.snapshot(quiet)
    sleep(1.5)
    with ExitStack() as stack:
        pair=paired75.Readers(eng,doc)
        watch=clients.install(observer)(stack,doc,quiet,pair)
        pair.origin=watch.t0
        try:
            watch.ready()
            try:
                with ExitStack() as gpu:
                    try:
                        study=Experiment(gpu,watch,doc,details,code,mat)
                        for j,op in enumerate(recipe['schedule']):
                            doc['rows'].append(study.batch(*op))
                            if j in [23,167,311,455,599]:print('DONE',j+1,flush=True)
                        doc['final_inputs']=study.verify_inputs()
                    finally:
                        watch.guard(True);doc['final_check']=True
                need(doc['seen'],'no compute client')
            finally:
                watch.guard(True);doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('nvrtc',type=Path)
    parser.add_argument('reference',type=Path)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--device',type=Path)
    group.add_argument('--prepare',action='store_true')
    x=parser.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'isolated Windows x64')
    recipe,expected=audit75.controls()
    p,inputs,_=a.a.prior.controls()
    b,binary=build75.build(x.nvrtc.resolve(strict=True))
    need(encoded(expected)==encoded(b),'compiled image')
    images=b['images']
    r,mat=form67.references(x.reference.resolve(strict=True),p)
    need(r==inputs,'preregistered input data')
    print('READY',digest(encoded(recipe)),len(mat),flush=True)
    if x.prepare:return
    dest=x.device.resolve()
    need(dest.name.endswith('.json.gz') and dest.parent.is_dir() and not dest.exists(),'fresh output')
    doc=dict(program=a.identity(),references=audit75.pins(),complete=False,rows=[])
    with dest.open('xb') as stream:
        try:
            acquire(doc,recipe,images,binary,mat)
            doc['complete']=True
            audit75.review(doc)
        except BaseException as exc:
            doc.update(complete=False,exception_type=type(exc).__name__)
            raise
        finally:
            stream.write(gzip.compress(encoded(doc),compresslevel=2,mtime=0))
            print('CLOSED',len(doc['rows']),doc['complete'],flush=True)
if __name__=='__main__':main()
