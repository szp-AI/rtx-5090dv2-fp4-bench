"""Opt-in, bounded crossover test of the initialization of two CUDA buffers.
Every input and output still makes a complete round trip. No device configuration
is changed. An idle GPU, previously sealed references and a pinned compiler are
required. Only the explicit --target mode starts device work.
"""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as clock
import ctypes as c,sys,argparse,shutil
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import need,read,save,sha,image_contract,locks,NS,I,B,PAD,EPOCH,N,RULE
import stream_run as run,stream_device as sd,client_watch,precheck,pdh_spacing
from stream_device import P,U,F,ref
import transfer_plan as plan
from transfer_plan import ARMS,TAG,ORDER,BLOCK,SIZE
class GPU(sd.GPU):
    def __init__(self,es,watch,dev,arm,image,doc):
        super().__init__(es,watch,dev,TAG,arm,image,doc)
        self.bytes=max(I,B)+2*PAD
        self.pin=P();self.buffer=U();self.first=P()
        cu=self.cu
        cu('cuMemAllocHost_v2',ref(self.pin),U(self.bytes))
        es.callback(cu,'cuMemFreeHost',self.pin)
        cu('cuMemAlloc_v2',ref(self.buffer),U(self.bytes))
        es.callback(cu,'cuMemFree_v2',self.buffer)
        cu('cuEventCreate',ref(self.first),0)
        es.callback(cu,'cuEventDestroy_v2',self.first)
        es.callback(self.sync)
        need(self.pin.value and self.buffer.value and not self.pin.value%16 and not self.buffer.value%16,'alignment')
        c.memset(self.pin,0x96,self.bytes)
        cu('cuMemcpyHtoD_v2',self.buffer,self.pin,U(self.bytes))
        self.verify_constants()
    def verify_constants(self):
        self.sync()
        scratch=(c.c_ubyte*self.bytes)()
        self.cu('cuMemcpyDtoH_v2',P(c.addressof(scratch)),self.buffer,U(self.bytes))
        need(c.string_at(self.pin,self.bytes)==bytes(scratch)==b'\x96'*self.bytes,'initialization source bytes')
    def reset(self,route,width):
        self.route=route;self.width=width
        self.step=0;self.prev=None;self.gaps=[];self.used=[]
    def fill(self,dest,n,tag):
        if tag in ('memset','replica'):
            self.cu('cuMemsetD8Async',dest,0x96,U(n),self.upload)
        elif tag=='host':
            self.cu('cuMemcpyHtoDAsync_v2',dest,self.pin,U(n),self.upload)
        elif tag=='device':
            self.cu('cuMemcpyDtoDAsync_v2',dest,self.buffer,U(n),self.upload)
        else:raise ValueError('unknown path')
    def transfer(self,s,epoch,rounds=32768):
        need(rounds in (1,32768) and epoch==0,'rounds')
        s.args[-1].value=rounds
        a,b,t,z,x=s.events;up=self.upload;down=self.download;stream=self.compute
        cu=self.cu;g=self.g;tag=self.route[self.step//self.width]
        cu('cuEventRecord',a,up)
        self.fill(s.dinput,I+2*PAD,tag)
        cu('cuMemcpyHtoDAsync_v2',s.args[0],P(s.a),U(I),up)
        self.fill(s.dout,B+2*PAD,tag)
        cu('cuEventRecord',b,up)
        cu('cuStreamWaitEvent',stream,b,0)
        if self.step==0:cu('cuEventRecord',self.first,stream)
        cu('cuEventRecord',t,stream)
        cu('cuLaunchKernel',self.fn,g['grid'],1,1,g['nt'],1,1,0,stream,s.argv,None)
        cu('cuEventRecord',z,stream)
        cu('cuStreamWaitEvent',down,z,0)
        cu('cuMemcpyDtoHAsync_v2',P(s.result_all.ctypes.data),s.dout,U(B+2*PAD),down)
        cu('cuMemcpyDtoHAsync_v2',P(s.echo_all.ctypes.data),s.dinput,U(I+2*PAD),down)
        cu('cuEventRecord',x,down)
        self.used.append(tag)
        self.step+=1
    def interval(self,start,stop):
        ms=F()
        self.cu('cuEventElapsedTime',ref(ms),start,stop)
        need(0<=ms.value<160000,'event interval')
        return round(ms.value*1e6)
    def received(self,s):
        events=super().received(s)
        _,_,t,z,_=s.events
        need(self.prev is None or self.prev.value!=z.value,'event reuse')
        self.gaps.append(0 if self.prev is None else self.interval(self.prev,t))
        self.prev=z
        return events
    def finish(self):
        self.sync()
        need(len(self.gaps)==self.step==self.width*len(self.route) and
            self.used==[a for a in self.route for _ in range(self.width)],'routing')
        return self.interval(self.first,self.prev)
    def control(self,mat,indices,watch):
        self.reset([*ARMS,'memset'],1)
        items=self.controls(mat,indices,watch)
        self.finish()
        return items
def execute(args):
    binding=plan.sealed()
    mod=sd.imports(args.release.resolve()/'r61',args.build.resolve())
    engine,frames,dev,observer,preflight,protocol=mod
    rule=read(root/'stream_plan.json')
    primary=protocol.prepared();arm=primary[TAG]
    need(arm==rule['arms'][TAG] and rule['stream_rule']==RULE,'kernel')
    contract=image_contract(TAG,arm['image'])
    epochs,leaves,roots=locks([x.resolve() for x in args.locks],contract,'pilot')
    need([q['lock']['manifest'] for q in epochs]==rule['main_manifests'],'reference identity')
    engines=sd.engines(epochs,engine,frames)
    controls,mat=run.new_controls(preflight,args.reference.resolve())
    image=preflight.compile_set(args.compiler.resolve(),primary)[TAG]
    need(sha(image)==contract['image'],'compiled image')
    quiet,eng=observer.dependencies()
    paths=plan.check_order(ORDER)
    if args.preflight:
        print('READY',binding,len(epochs),len(leaves),len(roots),len(mat),flush=True)
        return
    dest=args.target.resolve()
    need(shutil.disk_usage(dest.parent).free>320*2**20,'disk space')
    dest.mkdir()
    d=dict(format='buffer-crossover-1',complete=False,binding=binding,contract=contract,
           epochs=epochs,controls=controls,runs=[],verified_constants=False)
    raw=bytearray()
    try:
        precheck.wait_idle(quiet,args.wait)
        with ExitStack() as main:
            watch=pdh_spacing.monitor(observer,main,d,quiet,eng)
            try:
                watch.ready()
                try:
                    with ExitStack() as es:
                        driver=GPU(es,watch,dev,arm,image,d)
                        watch.guard(True)
                        d['before']=driver.control(mat,[0,1,2,3,4],watch)
                        for i,((e,r),route) in enumerate(zip(ORDER,paths,strict=True)):
                            a=e*EPOCH
                            log=run.Ledger([epochs[e]],leaves[a:a+SIZE],roots[a//N:(a+SIZE)//N])
                            driver.reset(route,BLOCK)
                            meta=dict(mode='pilot',epoch=e,rotation=r)
                            run.measure(driver,watch,[engines[e]],meta,log,SIZE)
                            meta.update(compute_span_ns=driver.finish(),gaps=driver.gaps,
                                        rows=log.rows,receipts=sha(log.raw),route=driver.route)
                            raw.extend(log.raw)
                            d['runs'].append(meta)
                            print('ROUND',i+1,'VERIFIED',len(log.rows),flush=True)
                        d['after']=driver.control(mat,[5,6,7,8,0],watch)
                        driver.verify_constants()
                        d['verified_constants']=True
                        watch.guard(True)
                        d['final_check']=True
                        need(d['seen'],'missing GPU context')
                finally:
                    watch.guard(True)
                    d['after_release']=True
            finally:d['end_ns']=clock()-watch.t0
        client_watch.audit(d);pdh_spacing.audit(d)
        need(binding==plan.sealed(),'source changed')
        d['complete']=True
    except BaseException as exc:
        d['exception_type']=type(exc).__name__
        raise
    finally:
        with (dest/'receipts.bin').open('xb') as f:f.write(raw)
        need((dest/'receipts.bin').read_bytes()==raw,'receipt readback')
        d['receipts_sha256']=sha(raw)
        save(dest/'run.json.gz',d)
        print('CLOSED',len(d['runs']),d['complete'],flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('release',type=Path);p.add_argument('build',type=Path)
    p.add_argument('locks',nargs=2,type=Path)
    p.add_argument('--compiler',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--wait',type=int,default=120)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--target',type=Path);group.add_argument('--preflight',action='store_true')
    execute(p.parse_args())

