"""One short supervised CTA mapping trial. No clocks, power or process changes."""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
import sys,ctypes as c,argparse,gzip,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shapes69 as a,image69,review69,form67,trial67
from shapes69 import WORDS,STRIDE,encoded,digest,need
from marks69 import LENGTH,GUARD,condense,validate

class Experiment(trial67.Experiment):
    def __init__(self,scope,guard,doc,programs,images,mat):
        super().__init__(scope,guard,doc,programs,images,mat)
        u=self.u
        self.buffer=u.U()
        self.cu('cuMemAlloc_v2',c.byref(self.buffer),u.U(LENGTH))
        scope.callback(self.cu,'cuMemFree_v2',self.buffer)
        self.trace=self.np.empty(LENGTH,'u1')
        caps={}
        for w in a.SIZE:
            n=u.I()
            self.cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',c.byref(n),self.func['dynamic'],32*w,u.U(0))
            caps[str(w)]=int(n.value)
        doc['dynamic_capacity']=caps
        review69.capacity(doc,programs)
    def batch(self,phase,index,side,pos,tag):
        u=self.u;cu=self.cu
        key,num,grid,trips,w,enabled=a.spec(tag);fn=self.func[key]
        origin=self.guard.t0
        begin=tick()-origin
        need(begin<95*10**9,'time budget')
        self.guard.guard()
        params=self.args[index][:num]
        if key=='dynamic':
            params=[params[0]+[u.U(self.buffer.value+GUARD if enabled else 0)]]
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
        marks=condense(self.np,self.trace,grid,enabled)
        validate(marks,grid,enabled,event,k1-k0)
        stop=tick()-origin
        return dict(phase=phase,index=index,side=side,pos=pos,tag=tag,count=4,launches=num,grid=grid,
            trips=trips,warps=w,markers=marks,include_start=begin,begin_ns=k0,end_ns=k1,checked_ns=stop,wall_ns=k1-k0,
            event_ns=event,with_checks_ns=stop-begin,words=4*WORDS,errors=0,boundaries=True)

def acquire(doc,recipe,details,code,mat):
    import observer,clients
    quiet,eng=observer.dependencies()
    clients.snapshot(quiet)
    sleep(1.5)
    with ExitStack() as stack:
        watch=clients.install(observer)(stack,doc,quiet,eng)
        try:
            watch.ready()
            try:
                with ExitStack() as gpu:
                    try:
                        study=Experiment(gpu,watch,doc,details,code,mat)
                        for j,op in enumerate(recipe['schedule']):
                            doc['rows'].append(study.batch(*op))
                            if j in [23,167,311,455]:print('DONE',j+1,flush=True)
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
    recipe,expected=review69.controls()
    p,inputs,_=a.prior.controls()
    b,binary=image69.compile_all(x.nvrtc.resolve(strict=True),recipe)
    need(encoded(expected)==encoded(b),'compiled image')
    images=b['images']
    r,mat=form67.references(x.reference.resolve(strict=True),p)
    need(r==inputs,'preregistered input data')
    print('READY',digest(encoded(recipe)),len(mat),flush=True)
    if x.prepare:return
    dest=x.device.resolve()
    need(dest.name.endswith('.json.gz') and dest.parent.is_dir() and not dest.exists(),'fresh output')
    doc=dict(program=review69.program(),references=review69.PINS,complete=False,rows=[])
    with dest.open('xb') as stream:
        try:
            acquire(doc,recipe,images,binary,mat)
            doc['complete']=True
            review69.review(doc)
        except BaseException as exc:
            doc.update(complete=False,exception_type=type(exc).__name__)
            raise
        finally:
            stream.write(gzip.compress(encoded(doc),mtime=0))
            print('CLOSED',len(doc['rows']),doc['complete'],flush=True)
if __name__=='__main__':main()
