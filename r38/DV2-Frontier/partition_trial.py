"""Matched one-, two-, four- and eight-CTA experiments. No miner or clock control.
Uses the archived images and CPU protocol, checks actual residency and reads all output.
Reports unsupported placement without assigning it a performance number.
"""
from pathlib import Path
import sys,time,os,ctypes as c,json,gzip,hashlib
from contextlib import ExitStack
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here.parent/'DV2-P0')]
import screen as sc
from screen import SYS,J,U,P,S,ref,I,check,need,np,geometry,SETS,SPLITS,WARPS
from guarded_confirm import Monitor
from paired_local import quiet,record,now
import fixtures
clock=time.perf_counter_ns
KINDS=['int8','fp4']
def rebuilt(folder,save):
    import freeze
    need(all(freeze.sha(folder/k)==v for k,v in freeze.TOOLS.items()),'tool mismatch')
    os.environ['PATH']=str(folder)+os.pathsep+os.environ['PATH']
    with os.add_dll_directory(str(folder)):
        lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
        for k in KINDS:
            src='#define SPARSE '+str(int(k=='fp4'))+'\n'+(here/'locality.cu').read_text('ascii')
            m={}
            blob,_=freeze.compile_only(lib,src,'-O3',record=m)
            need(all(m[t]==fixtures.INFO['records'][k][t] for t in ['unit_sha256','ptx_sha256','cubin_sha256']),'rebuild')
            path=here/(k+'.cubin')
            if save and not path.exists():
                with path.open('xb') as f:f.write(blob)
            if path.exists():need(path.read_bytes()==blob,'image')
    print('Reproduced both SM120a images')

def references():
    sc.schedule_test()
    out={}
    for kind in KINDS:
        for seed in SETS:
            x,y=sc.inputs(kind,seed)
            a,b,partial=fixtures.fixture(kind,seed)
            fixtures.check_packing(kind,a,b,partial)
            need(all(np.array_equal(l,r) for l,r in zip(x,(a,b))),'packed inputs')
            out[kind,seed]=(x,y)
    print('CPU inputs, masks, partial accumulators and complete reference digests verified',flush=True)
    return out

def device(es,watch,db,out):
    dll=c.WinDLL(str(SYS/'nvcuda.dll'))
    def cu(n,*args):check(dll,n,*args)
    cu('cuInit',0)
    n=I();cu('cuDeviceGetCount',ref(n));need(n.value==1,'one device')
    for key,want in [(16,170),(75,12),(76,0),(10,32),(39,1536)]:
        cu('cuDeviceGetAttribute',ref(n),key,0);need(n.value==want,'device')
    ctx=P();cu('cuDevicePrimaryCtxRetain',ref(ctx),0)
    es.callback(cu,'cuDevicePrimaryCtxRelease_v2',0)
    cu('cuCtxSetCurrent',ctx);es.callback(cu,'cuCtxSetCurrent',P())
    stream=P();cu('cuStreamCreate',ref(stream),1)
    es.callback(cu,'cuStreamDestroy_v2',stream)
    fun={}
    for k in KINDS:
        m,f=P(),P()
        cu('cuModuleLoadData',ref(m),S(fixtures.program(k)))
        es.callback(cu,'cuModuleUnload',m)
        cu('cuModuleGetFunction',ref(f),m,b'partitioned')
        cu('cuFuncGetAttribute',ref(n),4,f)
        need(n.value==fixtures.INFO['records'][k]['registers'],'registers')
        fun[k]=f
    cu('cuDeviceGetAttribute',ref(n),97,0)
    cap=n.value
    # Each SM receives the same total dynamic allocation for every split. The
    # hardware also reserves a per-CTA amount. Select before measuring any time.
    for f in fun.values():cu('cuFuncSetAttribute',f,8,min(cap,98304))
    out['occupancy_search']=[]
    for total in range(81920,min(cap,98304)+1,1024):
        row={}
        for kind,f in fun.items():
            row[kind]=[]
            for p in SPLITS:
                cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',ref(n),f,256//p,U(total//p))
                row[kind].append(n.value)
        out['occupancy_search'].append([total,row])
        if all(v==list(SPLITS) for v in row.values()):break
    else:raise RuntimeError('no matched residency')
    print('COMMON SM ALLOCATION',total,row,flush=True)
    start=clock()
    def sync():cu('cuStreamSynchronize',stream)
    def snapshot():
        need(clock()-start<50*10**9,'time budget')
        z=watch.guard()
        if z is None:z=watch.read()
        need(z['limit']==400 and z['C']<63 and not z['flags']&232,'health')
        return {k:z[k] for k in ['W','limit','C','clock','flags','util']}
    for kind in KINDS:
        spent=0
        for seed in SETS:
            (a,b),expected=db[kind,seed]
            with ExitStack() as scratch:
                def alloc(size):
                    need(0<size<13*1024**2,'size')
                    addr=U()
                    cu('cuMemAlloc_v2',ref(addr),U(size))
                    scratch.callback(cu,'cuMemFree_v2',addr)
                    return addr
                def upload(src):
                    addr=alloc(src.nbytes)
                    cu('cuMemcpyHtoD_v2',addr,P(src.ctypes.data),U(src.nbytes))
                    x=np.empty_like(src)
                    cu('cuMemcpyDtoH_v2',P(x.ctypes.data),addr,U(x.nbytes))
                    need(np.array_equal(x,src),'upload')
                    return addr
                def output(size):
                    pad=8192
                    addr=alloc(size+2*pad)
                    def fill():cu('cuMemsetD8Async',addr,0xa5,U(size+2*pad),stream)
                    def read():
                        raw=c.create_string_buffer(size+2*pad)
                        cu('cuMemcpyDtoH_v2',raw,addr,U(len(raw)))
                        need(raw[:pad]==raw[-pad:]==b'\xa5'*pad,'bounds')
                        return raw[pad:-pad]
                    return U(addr.value+pad),fill,read
                ap,bp=upload(a),upload(b)
                dest,ro,readout=output(expected[1][0])
                marker,rc,readmarker=output(WARPS*129*16)
                scratch.callback(sync)
                for phase,segs,detail,order in sc.protocol(seed):
                    args=[ap,bp,dest,marker,J(segs),J(int(detail))]
                    argv=(P*len(args))(*(c.addressof(x) for x in args))
                    for split in order:
                        before=snapshot()
                        grid,nt,_,ops=geometry(split,kind,segs)
                        ro();rc();sync()
                        begin=clock()
                        cu('cuLaunchKernel',fun[kind],grid,1,1,nt,1,1,total//split,stream,argv,None)
                        sync()
                        stop=clock()
                        after=snapshot()
                        spent+=stop-begin
                        need(0<stop-begin<150000000 and spent<10**9,'screen cap')
                        actual=sc.digest(readout())
                        need(actual==expected[segs][1],'output mismatch')
                        z=np.frombuffer(readmarker(),'<u4').reshape(WARPS,129,4)
                        status,ns,ids=sc.validate(z,expected[segs][2],split,detail)
                        # Renumber local SM labels within each launch. No stable device identifier.
                        _,ids=np.unique(ids,return_inverse=True)
                        r=dict(kind=kind,seed=seed,phase=phase,requested=split,grid=grid,nt=nt,
                            shared=total//split,ops=ops,start_ns=begin-start,wall_ns=stop-begin,pre=before,
                            post=after,output=actual,placement=status,ids=ids.tolist(),markers_ns=ns.tolist())
                        if phase=='observed' and status['eligible']:r['overlap']=sc.relations(ns,ids,split)
                        out['runs'].append(r)
                print('VERIFIED',kind,seed,'eligible',sum(x['placement']['eligible'] for x in out['runs'][-16:]),'/16',flush=True)
    watch.guard(force=True)
    need(watch.card==quiet.health(),'setup')

def run(dest):
    db=references()
    if not dest:return
    need(not dest.exists(),'new file only')
    out=dict(scope='synthetic placements only',complete=False,script=sc.file(Path(__file__)),
             images={k:sc.digest(sc.program(k)) for k in KINDS},runs=[])
    deadline=time.monotonic()+180
    print('READY',now(),flush=True)
    while quiet.competing():
        need(time.monotonic()<deadline,'busy')
        time.sleep(.4)
    with ExitStack() as es:
        watch=Monitor(es)
        try:
            watch.ready()
            with ExitStack() as gpu:device(gpu,watch,db,out)
            out['complete']=True
        except BaseException as ex:
            out['error']=str(ex)
            raise
        finally:
            out.update(samples=watch.all,rechecks=watch.rechecks,context_seen=watch.seen_self)
            print('GPU RELEASED',now(),flush=True)
            if not out['complete']:record(dest,out)
    record(dest,out)
if __name__=='__main__':
    if len(sys.argv)==1:run(None)
    elif len(sys.argv)==3 and sys.argv[1]=='--device':run(here/sys.argv[2])
    elif len(sys.argv) in (3,4) and sys.argv[1]=='--rebuild':
        rebuilt(Path(sys.argv[2]).resolve(),len(sys.argv)==4 and sys.argv[3]=='--save')
    else:raise ValueError('--device NEW_FILE or --rebuild TOOL_DIR [--save]')
