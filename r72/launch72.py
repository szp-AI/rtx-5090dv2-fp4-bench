"""Fixed placements for the same numerical kernel. One supervised invocation."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick,sleep
import ctypes as c,sys,gzip,argparse,os,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shape72 as s,marks72 as mr,build72
from shape72 import HERE,BASE,need,sha,enc,K,parse,WORDS,labels

def jobs(plan):
    for j in range(3):
        for i,t in enumerate(labels):yield ('layout' if not j else 'warm',-1,j,j,i,t)
    for r in plan['order']:yield ('score',*r)
class Device:
    def __init__(self,es,watch,doc,detail,images,inputs):
        import device as u
        self.u=u;self.w=watch;self.v=v=u.Work(es,watch,doc,detail,images,inputs)
        np=v.np
        self.driver=cu=v.cu
        self.db=inputs
        self.res=u.U()
        cu('cuMemAlloc_v2',u.ref(self.res),u.U(mr.BYTES))
        es.callback(cu,'cuMemFree_v2',self.res)
        self.raw=np.empty(mr.BYTES,'u1')
        r={}
        for w in K:
            n=u.I()
            cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',u.ref(n),v.fs['flex'],32*w,u.U(0))
            need(0<n.value*w<=48,'occupancy')
            r[str(w)]=n.value
        doc['active_blocks']=r
        es.callback(cu,'cuStreamSynchronize',v.stream)
    def execute(self,phase,rep,group,index,i,tag):
        u=self.u;w=self.v;cu=self.driver;np=w.np
        fn,width,grid,on=parse(tag)
        def stamp():return tick()-self.w.t0
        a=stamp();need(a<90*10**9,'time limit')
        self.w.guard()
        raw=list(w.ins[index][0])
        if fn=='flex':raw.append(u.U(self.res.value+mr.PAD if on else 0))
        args=(u.P*len(raw))(*(c.addressof(z) for z in raw))
        cu('cuMemsetD8Async',w.out,0x96,u.U(u.STRIDE),w.stream)
        cu('cuMemsetD8Async',self.res,0x96,u.U(mr.BYTES),w.stream)
        cu('cuStreamSynchronize',w.stream)
        start=stamp()
        cu('cuEventRecord',w.start,w.stream)
        cu('cuLaunchKernel',w.fs[fn],grid,1,1,32*width,1,1,0,w.stream,args,None)
        cu('cuEventRecord',w.stop,w.stream)
        cu('cuStreamSynchronize',w.stream)
        end=stamp()
        ms=u.F();cu('cuEventElapsedTime',u.ref(ms),w.start,w.stop)
        event=round(ms.value*10**6)
        need(0<event<1200*10**6 and 0<end-start<1400*10**6,'duration')
        self.w.guard()
        b=w.host
        cu('cuMemcpyDtoH_v2',u.P(b.ctypes.data),w.out,u.U(u.STRIDE))
        need((b[:u.PAD]==0x96).all() and (b[-u.PAD:]==0x96).all(),'boundary')
        need(np.array_equal(b[u.PAD:-u.PAD].view('<u4'),w.gold[index]),'FP32')
        cu('cuMemcpyDtoH_v2',u.P(self.raw.ctypes.data),self.res,u.U(mr.BYTES))
        markers=mr.record(np,self.raw,grid,on)
        mr.audit(markers,grid,on)
        finish=stamp()
        return dict(phase=phase,rep=rep,group=group,index=index,slot=i,tag=tag,words=WORDS,errors=0,
           guard=True,include_start=a,begin_ns=start,end_ns=end,checked_ns=finish,wall_ns=end-start,event_ns=event,markers=markers)
    def inputs(self):
        np=self.v.np;u=self.u;total=0
        for index,(ab,_,_) in enumerate(self.db):
            for x,p in zip(ab,self.v.ins[index][0][:2],strict=True):
                a=np.empty_like(x)
                self.driver('cuMemcpyDtoH_v2',u.P(a.ctypes.data),p,u.U(a.nbytes))
                need(np.array_equal(a,x),'source after')
                total+=1
        need(total==18,'input count')
        return total
def run(doc,plan,detail,bin,inputs):
    import observer,clients
    quiet,eng=observer.dependencies()
    clients.snapshot(quiet);sleep(1.5)
    with ExitStack() as state:
        watch=clients.install(observer)(state,doc,quiet,eng)
        try:
            watch.ready()
            try:
                with ExitStack() as gpu:
                    try:
                        trial=Device(gpu,watch,doc,detail,bin,inputs)
                        for i,k in enumerate(jobs(plan)):
                            doc['rows'].append(trial.execute(*k))
                            if i in (41,237,433,629):print('CHECKED',i+1,flush=True)
                        doc['verified_inputs']=trial.inputs()
                    finally:
                        watch.guard(True);doc['final_check']=True
                need(doc['seen'],'client')
            finally:
                watch.guard(True);doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('compiler',type=Path)
    parser.add_argument('sources',type=Path)
    choice=parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--device',type=Path)
    choice.add_argument('--prepare',action='store_true')
    z=parser.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'Windows x64')
    import review72 as review
    plan,images=review.contract()
    actual,binaries=build72.build(z.compiler.resolve(strict=True),plan)
    need(enc(actual)==enc(images),'binaries')
    import preflight
    d,mat=preflight.replay(z.sources.resolve(strict=True),BASE/'r61/host.json')
    need(d['inputs']==plan['data'] and len(mat)==9 and all(len(v[0])==2 for v in mat),'logical input')
    print('PREPARED',sha(enc(plan)),len(mat),flush=True)
    if z.prepare:return
    f=z.device.resolve()
    need(f.parent.is_dir() and not f.exists() and f.name.endswith('.json.gz'),'fresh result')
    doc=dict(complete=False,rows=[],sources=review.sources(),plan=sha(enc(plan)),images=sha(enc(images)))
    with f.open('xb') as out:
        try:
            run(doc,plan,images['images'],binaries,mat)
            doc['complete']=True
            review.review(doc)
        except BaseException as exc:
            doc.update(complete=False,reason=type(exc).__name__)
            raise
        finally:
            out.write(gzip.compress(enc(doc),mtime=0))
            print('FINISHED',doc['complete'],len(doc['rows']),flush=True)
if __name__=='__main__':main()
