"""Short supervised trial for a single idle Windows card. Never modifies settings."""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
import sys,ctypes as c,argparse,gzip,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
from design67 import WORDS,SHOTS,STRIDE,need,encoded,digest,config
import form67,check67

class Experiment:
    def __init__(self,scope,guard,doc,programs,images,mat):
        import numpy as np,device as u
        self.u=u;self.np=np
        self.guard=guard
        self.cu,self.stream,self.start,self.stop,self.func,active,allocate=u.card(scope,programs,images,guard.q.SYS)
        need(u.PAD==16384 and u.STRIDE==STRIDE and SHOTS==4,'alignment')
        check67.caps(active,programs)
        doc['device_capacity']=active
        self.out=allocate(4*STRIDE)
        self.actual=np.empty((4,STRIDE),'u1')
        self.output=self.actual[:,u.PAD:-u.PAD].view('<u4').reshape(4,WORDS)
        need(np.shares_memory(self.output,self.actual) and self.output.strides==(STRIDE,4),'view')
        self.allocations=[];self.expected=[];self.args=[]
        for index,(ab,meta,gold) in enumerate(mat):
            dev=[]
            for value in (ab,meta):
                addr=allocate(value.nbytes)
                self.cu('cuMemcpyHtoD_v2',addr,u.P(value.ctypes.data),u.U(value.nbytes))
                dev.append((addr,value))
            self.allocations.append(dev)
            self.expected.append(gold.view('<u4').reshape(4,WORDS))
            slots=[]
            for i in range(4):
                slots.append([u.U(dev[0][0].value+i*12533760),u.U(dev[1][0].value+i*18360),
                    u.U(self.out.value+u.PAD+i*STRIDE),u.J(1 if index==0 else 32768)])
            self.args.append(slots)
        free,total=u.U(),u.U()
        self.cu('cuMemGetInfo_v2',c.byref(free),c.byref(total))
        need(free.value>=4*2**30,'device memory reserve')
        doc['uploads']=self.verify_inputs()
        # Verify the strided output view with known failures outside timed work.
        self.actual.fill(0x96)
        self.output[:]=self.expected[0]
        self.compare(0)
        for i in range(4):
            for offset in [0,u.PAD-1,u.PAD,STRIDE-u.PAD-1,STRIDE-u.PAD,STRIDE-1]:
                self.actual[i,offset]^=1
                try:self.compare(0)
                except ValueError:pass
                else:raise RuntimeError('missed host fault')
                self.actual[i,offset]^=1
        guard.guard(True)
    def verify_inputs(self):
        u=self.u;np=self.np;result=[]
        for bundle in self.allocations:
            row=[]
            for ptr,value in bundle:
                r=np.empty_like(value)
                self.cu('cuMemcpyDtoH_v2',u.P(r.ctypes.data),ptr,u.U(value.nbytes))
                need(np.array_equal(r,value),'changed inputs')
                row.append(digest(r))
            result.append(row)
        return result
    def compare(self,index):
        pad=self.u.PAD
        need((self.actual[:,:pad]==0x96).all() and (self.actual[:,-pad:]==0x96).all(),'guard zone')
        need(self.np.array_equal(self.output,self.expected[index]),'output')
    def batch(self,phase,index,side,pos,tag):
        u=self.u;cu=self.cu
        key,num,grid,trips=config(tag);fn=self.func[key]
        origin=self.guard.t0
        begin=tick()-origin
        need(begin<95*10**9,'time budget')
        self.guard.guard()
        argv=[(u.P*4)(*(c.addressof(v) for v in args)) for args in self.args[index][:num]]
        cu('cuMemsetD8Async',self.out,0x96,u.U(4*STRIDE),self.stream)
        cu('cuStreamSynchronize',self.stream)
        k0=tick()-origin
        cu('cuEventRecord',self.start,self.stream)
        for arg in argv:
            cu('cuLaunchKernel',fn,grid,1,1,128,1,1,0,self.stream,arg,None)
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
        stop=tick()-origin
        return dict(phase=phase,index=index,side=side,pos=pos,tag=tag,count=4,launches=num,grid=grid,
            trips=trips,include_start=begin,begin_ns=k0,end_ns=k1,checked_ns=stop,wall_ns=k1-k0,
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
                            if j in [7,103,199]:print('DONE',j+1,flush=True)
                        doc['final_inputs']=study.verify_inputs()
                    finally:
                        watch.guard(True);doc['final_check']=True
                need(doc['seen'],'no compute client')
            finally:
                watch.guard(True);doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('nvrtc',type=Path)
    a.add_argument('reference',type=Path)
    group=a.add_mutually_exclusive_group(required=True)
    group.add_argument('--device',type=Path)
    group.add_argument('--prepare',action='store_true')
    x=a.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'isolated Windows x64')
    recipe,inputs,images=check67.controls()
    b,binary=form67.builds(x.nvrtc.resolve(strict=True),recipe,False)
    need(images==b['images'],'compiled image')
    r,mat=form67.references(x.reference.resolve(strict=True),recipe)
    need(r==inputs,'preregistered input data')
    print('READY',digest(encoded(recipe)),len(mat),flush=True)
    if x.prepare:return
    dest=x.device.resolve()
    need(dest.name.endswith('.json.gz') and dest.parent.is_dir() and not dest.exists(),'fresh output')
    doc=dict(program=check67.program(),references=check67.PINS,complete=False,rows=[])
    with dest.open('xb') as stream:
        try:
            acquire(doc,recipe,images,binary,mat)
            doc['complete']=True
            check67.review(doc)
        except BaseException as exc:
            doc.update(complete=False,exception_type=type(exc).__name__)
            raise
        finally:
            stream.write(gzip.compress(encoded(doc),mtime=0))
            print('CLOSED',len(doc['rows']),doc['complete'],flush=True)
if __name__=='__main__':main()
