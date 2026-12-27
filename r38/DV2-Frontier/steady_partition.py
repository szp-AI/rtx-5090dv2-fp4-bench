"""Two previously unseen synthetic inputs per precision. Fixed ABBA by partition.
Only --device conducts a bounded benchmark. Do not change miner, power or frequencies.
Wall time includes every comparison, endpoint check, synchronization and observer pause.
"""
import sys,time,ctypes as c,os,json,gzip
from contextlib import ExitStack
from pathlib import Path
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from partition_trial import (sc,fixtures,Monitor,quiet,record,now,P,J,U,I,S,need,ref,
    check,geometry,WARPS,SYS,np,KINDS,clock)
from paired_local import pc,sha
import freeze
SEEDS=[621429,905579]
BEST={'fp4':8,'int8':2}
GROUP=16
ALLOCATION=82944
PERIOD=21_000_000_000
WARM=1_500_000_000
PAD=16384
def order():
    for kind in ['fp4','int8']:
        for side,seed in enumerate(SEEDS):
            for p in ([1,BEST[kind]] if side==0 else [BEST[kind],1]):
                yield kind,seed,p
def prepare(kind,seed):
    need(seed in SEEDS and seed not in fixtures.SETS,'fresh')
    a,b,one=(fixtures.int_data if kind=='int8' else fixtures.fp_data)(seed)
    fixtures.check_packing(kind,a,b,one)
    out,warp=fixtures.target(one,128)
    need(out.flags.c_contiguous and out.size==2785280 and not (out.view('u4')==0xffffffff).any(),'gold')
    meta=dict(tiles=sha(a.tobytes()),desc=sha(b.tobytes()),gold=sha(out.tobytes()),partial=sha(warp.tobytes()))
    return a,b,out,warp,meta
def pack(folder):
    need(all(freeze.sha(folder/name)==h for name,h in freeze.TOOLS.items()),'compiler files')
    os.environ['PATH']=str(folder)+os.pathsep+os.environ['PATH']
    with os.add_dll_directory(str(folder)):
        lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
        src=(base/'endpoints.cu').read_text('ascii')
        a,b={},{}
        v,_=freeze.compile_only(lib,src,'-O3',record=a)
        v2,_=freeze.compile_only(lib,src,'-O3',record=b)
        need(v==v2 and a['cubin_sha256']==sha(v) and a['unit_sha256']==sha(src.encode('ascii')),'rebuild')
        return v,a

def classify(raw,gold,p):
    a=np.frombuffer(raw,dtype='<u4').reshape(-1,WARPS,2,4)
    need((a[:,:,0,3]==0).all() and (a[:,:,1,3]==gold[None,:,-1]).all(),'partial output')
    x=a.astype(np.int64)
    ns=x[:,:,:,0]+(x[:,:,:,1]<<32)
    need((ns[:,:,1]>ns[:,:,0]).all() and (ns[:,:,0]>0).all(),'timer')
    ids=a[:,:,0,2]
    need((ids<1024).all(),'SM labels')
    same=(ids==a[:,:,1,2]).all(1)
    chunks=ids.reshape(len(ids),-1,8//p)
    intra=(chunks==chunks[:,:,:1]).all((1,2))
    sorted_ids=np.argsort(ids,kind='stable',axis=1)
    groups=np.take_along_axis(ids,sorted_ids,axis=1).reshape(len(ids),170,8)
    counts=(groups==groups[:,:,:1]).all((1,2)) & (np.diff(groups[:,:,0].astype('i8'),axis=1)>0).all(1)
    z=np.take_along_axis(ns,sorted_ids[:,:,None],axis=1).reshape(len(ids),170,8,2)
    common=(z[:,:,:,1].min(2)>z[:,:,:,0].max(2)).all(1)
    valid=same & intra & counts & common
    return [int(valid.sum()),int((~same).sum()),int((~intra).sum()),int((~counts).sum()),int((~common).sum())]
def selftest():
    gold=np.ones((WARPS,129),'u4')
    a=np.zeros((GROUP,WARPS,2,4),'<u4')
    a[:,:,1,3]=1
    a[:,:,0,0]=2
    a[:,:,1,0]=9
    a[:,:,:,2]=(np.arange(WARPS)//8)[None,:,None]
    for p in [1,2,4,8]:need(classify(a,gold,p)==[GROUP,0,0,0,0],'placement control')
    a[0,0,1,2]=3
    a[1,0,:,0]=[10,20]
    a[2,0,:,2]=1
    need(classify(a,gold,2)==[GROUP-3,1,1,1,1],'placement rejection')
    a[3,1,1,3]=0
    try:classify(a,gold,2)
    except ValueError:return
    raise ValueError('partial output not rejected')

class Device:
    def __init__(self,es,watch,images):
        self.watch=watch
        self.dll=c.WinDLL(str(SYS/'nvcuda.dll'))
        cu=self.cu
        cu('cuInit',0)
        n=I();cu('cuDeviceGetCount',ref(n));need(n.value==1,'GPU count')
        for key,want in [(16,170),(75,12),(76,0),(10,32),(39,1536)]:
            cu('cuDeviceGetAttribute',ref(n),key,0);need(n.value==want,'device')
        ctx=P();cu('cuDevicePrimaryCtxRetain',ref(ctx),0)
        es.callback(cu,'cuDevicePrimaryCtxRelease_v2',0)
        cu('cuCtxSetCurrent',ctx);es.callback(cu,'cuCtxSetCurrent',P())
        self.stream=P()
        cu('cuStreamCreate',ref(self.stream),1)
        es.callback(cu,'cuStreamDestroy_v2',self.stream)
        self.events=[P(),P()]
        for e in self.events:
            cu('cuEventCreate',ref(e),0);es.callback(cu,'cuEventDestroy_v2',e)
        self.fun={}
        for k,binary in images.items():
            m,f=P(),P()
            cu('cuModuleLoadData',ref(m),S(binary));es.callback(cu,'cuModuleUnload',m)
            name=b'partitioned' if k in KINDS else k.encode()
            cu('cuModuleGetFunction',ref(f),m,name)
            if k in KINDS:
                cu('cuFuncGetAttribute',ref(n),4,f)
                need(n.value==fixtures.INFO['records'][k]['registers'],'registers')
                cu('cuFuncSetAttribute',f,8,98304)
                for p in (1,BEST[k]):
                    cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',ref(n),f,256//p,U(ALLOCATION//p))
                    need(n.value==p,'occupancy')
            self.fun[k]=f
    def cu(self,name,*args):check(self.dll,name,*args)
    def sync(self):self.cu('cuStreamSynchronize',self.stream)
    def energy(self):
        v=U()
        need(self.watch.lib.nvmlDeviceGetTotalEnergyConsumption(self.watch.handle,ref(v))==0,'energy')
        return v.value
    def meter(self):
        z=self.watch.guard()
        if z is None:z=self.watch.read()
        need(z['C']<63 and z['limit']==400 and not z['flags']&232,'operating point')
        return [z[k] for k in ['W','clock','C','util','flags','limit']]
    def entry(self,es,kind,seed,p,data):
        a,b,out,gold,meta=data
        cu=self.cu
        def alloc(n):
            need(0<n<32*1024**2,'allocation')
            buf=U();cu('cuMemAlloc_v2',ref(buf),U(n));es.callback(cu,'cuMemFree_v2',buf)
            return buf
        def read(ptr,n):
            raw=c.create_string_buffer(n)
            cu('cuMemcpyDtoH_v2',raw,ptr,U(n))
            return raw.raw
        def upload(src):
            buf=alloc(src.nbytes)
            cu('cuMemcpyHtoD_v2',buf,P(src.ctypes.data),U(src.nbytes))
            need(read(buf,src.nbytes)==src.tobytes(),'upload roundtrip')
            return buf
        def fill(buf,n,v):cu('cuMemsetD8Async',buf,v,U(n),self.stream)
        def guarded(n):
            buf=alloc(n+2*PAD)
            fill(buf,n+2*PAD,0xa5)
            x=U(buf.value+PAD)
            def edge():
                need(read(buf,PAD)==read(U(x.value+n),PAD)==b'\xa5'*PAD,'guard')
            return x,edge
        ap,bp,target=map(upload,(a,b,out))
        dst,do=guarded(out.nbytes)
        tr,dt=guarded(WARPS*129*16)
        compact,dc=guarded(GROUP*WARPS*32)
        scores,ds=guarded(4*GROUP)
        es.callback(self.sync)
        checker=pc.blocks(out.size)
        grid,nt,_,ops=geometry(p,kind,128)
        def pack_args(v):return (P*len(v))(*(c.addressof(x) for x in v))
        main=[ap,bp,dst,tr,J(128),J(0)]
        checks=[[dst,target,J(out.size//4),U(scores.value+4*i)] for i in range(GROUP)]
        ends=[[tr,U(compact.value+32*WARPS*i),J(WARPS)] for i in range(GROUP)]
        argv=pack_args(main);cg=list(map(pack_args,checks));eg=list(map(pack_args,ends))
        def launch():cu('cuLaunchKernel',self.fun[kind],grid,1,1,nt,1,1,ALLOCATION//p,self.stream,argv,None)
        def verify(i):cu('cuLaunchKernel',self.fun['all_words'],checker,1,1,256,1,1,0,self.stream,cg[i],None)
        def copy(i):cu('cuLaunchKernel',self.fun['endpoints'],(WARPS+255)//256,1,1,256,1,1,0,self.stream,eg[i],None)
        def score(n,off=0):need((np.frombuffer(read(scores,n*4),'<u4')==checker*256-off).all(),'results')
        def edges():do();dt();dc();ds()
        self.meter()
        for pos in (0,out.nbytes-4):
            cu('cuMemcpyDtoDAsync_v2',dst,target,U(out.nbytes),self.stream)
            fill(U(dst.value+pos),4,255);fill(scores,4,0);verify(0);self.sync()
            score(1,1)
        need(read(dst,out.nbytes)==b'\xff'*out.nbytes,'poison')
        fill(scores,4,0);launch();self.sync()
        need(read(dst,out.nbytes)==out.tobytes(),'initial output')
        copy(0);verify(0);self.sync();score(1);edges()
        first=classify(read(compact,32*WARPS),gold,p)
        need(first[0]==1,'first placement')
        def window(duration):
            rows=[]
            self.sync()
            charge=duration==PERIOD
            if charge:initial=self.energy()
            begin=clock()
            while True:
                pre=self.meter()
                t=clock()
                fill(scores,4*GROUP,0)
                fill(compact,32*WARPS*GROUP,0xff)
                cu('cuEventRecord',self.events[0],self.stream)
                for i in range(GROUP):
                    launch();copy(i);verify(i)
                cu('cuEventRecord',self.events[1],self.stream)
                self.sync()
                ms=c.c_float()
                cu('cuEventElapsedTime',ref(ms),*self.events)
                score(GROUP)
                validity=classify(read(compact,GROUP*32*WARPS),gold,p)
                edges()
                end=clock()
                rows.append([t-begin,end-begin,round(ms.value*1e6),pre,validity])
                need(0<end-t<600000000 and 0<ms.value<600,'duration')
                if end-begin>=duration:break
            post=self.meter()
            self.sync()
            delta=clock()-begin
            energy=self.energy()-initial if charge else None
            return dict(wall_ns=delta,energy_mJ=energy,batches=rows,after=post)
        warm=window(WARM)
        timed=window(PERIOD)
        need(read(target,out.nbytes)==out.tobytes(),'gold drift')
        need(read(dst,out.nbytes)==b'\xff'*out.nbytes,'final poison')
        need(read(tr,WARPS*129*16)==np.concatenate([
                np.full((WARPS,1),0xffffffff,'<u4'),
                np.full((WARPS,127),0xa5a5a5a5,'<u4'),
                np.full((WARPS,1),0xffffffff,'<u4')],axis=1).repeat(4,axis=1).tobytes(),'trace bounds')
        edges()
        total=GROUP*len(timed['batches'])
        common=sum(x[4][0] for x in timed['batches'])
        print('WINDOW',kind,seed,p,round(ops*total/(timed['wall_ns']*1000),3),
              'TOPS, placement',common,'/',total,now(),flush=True)
        return dict(kind=kind,seed=seed,requested=p,ops=ops,reference=meta,precheck=True,
             guards=True,faults=2,initial=first,warm=warm,timed=timed)

def main(folder,dest):
    selftest()
    sc.schedule_test()
    extra,extra_meta=pack(folder)
    images={k:sc.program(k) for k in KINDS}
    images.update(all_words=pc.CHECKER,endpoints=extra)
    db={(k,s):prepare(k,s) for s in SEEDS for k in KINDS}
    need(len({m[4]['gold'] for m in db.values()})==4,'holdout')
    result=dict(scope='synthetic paired wall clock, monitor, endpoint and output checks included',
        scored=False,complete=False,images={k:sha(v) for k,v in images.items()},
        endpoints=extra_meta,groups=GROUP,alloc=ALLOCATION,rows=[],
        scripts={n:sha((base/n).read_bytes()) for n in ['steady_partition.py','partition_trial.py','fixtures.py','screen.py']})
    print('CPU CHECKED',len(db),'image',extra_meta['cubin_sha256'],flush=True)
    if dest is None:return
    need(not dest.exists(),'new location required')
    probe=json.loads(gzip.decompress((base/'partition01.json.gz').read_bytes()))
    need(probe['complete'] and len(probe['runs'])==64 and all(r['placement']['eligible'] for r in probe['runs']),'preflight')
    for k in KINDS:
        total={p:sum(q['wall_ns'] for q in probe['runs'] if q['kind']==k and
               q['requested']==p and q['phase'] in ('forward','reverse')) for p in fixtures.SPLITS}
        need(min(total,key=total.get)==BEST[k],'winner')
    until=time.monotonic()+240
    print('READY FOR PAUSE',now(),flush=True)
    while quiet.competing():
        need(time.monotonic()<until,'busy')
        time.sleep(.4)
    with ExitStack() as es:
        w=Monitor(es)
        begin=clock()
        try:
            w.ready()
            with ExitStack() as gpu:
                v=Device(gpu,w,images)
                for k,s,p in order():
                    need(clock()-begin<230*10**9,'trial budget')
                    with ExitStack() as temp:
                        start=clock()-begin
                        x=v.entry(temp,k,s,p,db[k,s])
                        x.update(start_ns=start,end_ns=clock()-begin)
                        result['rows'].append(x)
            w.guard(force=True)
            need(w.card==quiet.health(),'setup')
            result['complete']=True
        except BaseException as exc:
            result['reason']=str(exc)
            raise
        finally:
            print('GPU RELEASED',now(),flush=True)
            result.update(samples=w.all,rechecks=w.rechecks,seen=w.seen_self,elapsed_ns=clock()-begin)
            record(dest,result)
if __name__=='__main__':
    need(len(sys.argv)==2 or len(sys.argv)==4 and sys.argv[2]=='--device','TOOL_DIR [--device NEW_FILE]')
    main(Path(sys.argv[1]).resolve(),base/sys.argv[3] if len(sys.argv)==4 else None)
