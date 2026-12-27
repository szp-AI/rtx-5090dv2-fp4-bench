"""Short, isolated diagnostic of synthetic matrix work only on Windows.
Use --check for a host-only dry run. Never starts/stops other programs or changes clocks.
No network, mining or account access. Absolute markers and process IDs are not saved.
"""
from contextlib import ExitStack
from pathlib import Path
import argparse,sys,json,os,hashlib,ctypes as c,time,gzip,math
from importlib.util import spec_from_file_location,module_from_spec
here=Path(__file__).resolve().parent
def need(x,label):
    if not x:raise RuntimeError(label)
def pinned(file,tag):
    need(hashlib.sha256(file.read_bytes()).hexdigest()==tag,'mismatch '+file.name)
def import_one(name,file):
    spec=spec_from_file_location(name,file)
    v=module_from_spec(spec);spec.loader.exec_module(v);return v
def load_sources(args):
    global host,pm,pt,sc,np
    entry=args.joint.resolve(strict=True)
    pinned(entry,'b7bbdacd1bbceec0f8aef183596d171f8a38c881f3534fa5cf6fb438f65a4eeb')
    host=import_one('joint55',entry)
    pmfile=args.helper.resolve(strict=True)
    pinned(pmfile,'c25cfdaef50dd9ab09154fc9fdb043c949699497debcaf1807f7c08c99c9c6f9')
    pm=import_one('pmhelper',pmfile)
    src=args.fixture.resolve(strict=True)
    for file,h in [('DV2-Frontier/partition_trial.py','b137757b89d56159085a541bd463dde9fcf978b5cb8cddb3741f91b37bdeefc8'),
        ('DV2-Frontier/screen.py','27d274cb2f22c9dfbefcf67d9e185e3213a796af0abd32bbeb57e98ecb4292b8'),
        ('DV2-P0/guarded_confirm.py','c6dd045112ebf36f55028acb1696997b70d850ec8f61c3a69b49e087509ddb4c'),
        ('DV2-P0/paired_local.py','561771cf1210521feb23e6bbd94883de2b6fc2369c5b442eab59ad22476871e1')]:
        pinned(src/file,h)
    pt=import_one('trial',src/'DV2-Frontier/partition_trial.py')
    sc=pt.sc;np=sc.np
    need(sys.platform=='win32' and c.sizeof(pm.P)==8 and c.sizeof(pm.Kernel)==104,'ABI')
    need(pm.DLL==host.plan.libs and pt.WARPS==1360,'inputs')

def book():
    # (name, input, CTAs/SM, all 129 markers). Zero layout means the fixed control.
    controls=[(t,0,0,0) for t in ['fp4','int8','scalar','h32']]
    fp=[('fp4',s,b,trace) for s in pt.SETS for b,trace in [(2,1),(4,1),(8,1),(4,0)]]
    mixed=fp+[('int8',s,4,1) for s in pt.SETS]
    # Fixed counterbalanced order. Calibration at the beginning and end.
    cases=[('T',controls+mixed),('R',mixed[::-1]),('M',fp),('B',fp[::-1]),
           ('X',fp),('S',fp[::-1]),('D',fp),('T',mixed[::-1]+controls[::-1])]
    need(sum(len(v) for _,v in cases)==78,'case count')
    return cases
def names(k):
    return [host.plan.metrics[t]+'.sum' for t in host.main+k]

def common_setup(stack,cu,db):
    P,U,I,J,S,ref=pm.P,pm.U,pm.I,pm.J,pm.S,pm.ref
    n=I();stream=P()
    cu('cuStreamCreate',ref(stream),1);stack.callback(cu,'cuStreamDestroy_v2',stream)
    events=[P(),P()]
    for ev in events:
        cu('cuEventCreate',ref(ev),0)
        stack.callback(cu,'cuEventDestroy_v2',ev)
    def sync():cu('cuStreamSynchronize',stream)
    def alloc(size):
        need(0<size<=13*1024**2,'buffer')
        x=U()
        cu('cuMemAlloc_v2',ref(x),U(size));stack.callback(cu,'cuMemFree_v2',x)
        return x
    def upload(a):
        need(a.flags.c_contiguous,'layout')
        dev=alloc(a.nbytes)
        cu('cuMemcpyHtoD_v2',dev,P(a.ctypes.data),U(a.nbytes))
        b=np.empty_like(a)
        cu('cuMemcpyDtoH_v2',P(b.ctypes.data),dev,U(a.nbytes))
        need(np.array_equal(a,b),'static input upload')
        return dev
    def output(size):
        pad=8192
        x=alloc(size+2*pad)
        def fill():cu('cuMemsetD8Async',x,165,U(size+2*pad),stream)
        def read():
            raw=c.create_string_buffer(size+2*pad)
            cu('cuMemcpyDtoH_v2',raw,x,U(len(raw)))
            need(raw[:pad]==raw[-pad:]==bytes([165])*pad,'boundary check')
            return raw[pad:-pad]
        return U(x.value+pad),fill,read
    targets={}
    for k in ['fp4','int8']:
        mod=P();f=P()
        cu('cuModuleLoadData',ref(mod),S(pt.fixtures.program(k)))
        stack.callback(cu,'cuModuleUnload',mod)
        cu('cuModuleGetFunction',ref(f),mod,b'partitioned')
        cu('cuFuncGetAttribute',ref(n),4,f)
        need(n.value==pt.fixtures.INFO['records'][k]['registers'],'register file')
        targets[k]=f
    cu('cuDeviceGetAttribute',ref(n),97,0)
    cap=min(n.value,98304)
    for f in targets.values():cu('cuFuncSetAttribute',f,8,cap)
    for total in range(81920,cap+1,1024):
        ok=True
        for f in targets.values():
            for b in pt.SPLITS:
                cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',ref(n),f,256//b,U(total//b))
                ok &= n.value==b
        if ok:break
    else:raise RuntimeError('residency')
    tiles={key:[upload(v) for v in r[0]] for key,r in db.items()}
    size=next(iter(db.values()))[1][128][0]
    out,clear,read=output(size)
    stamp,zero,markers=output(1360*129*16)
    stack.callback(sync)
    def launch(case,before=None,after=None):
        kind,seed,b,detail=case
        grid,nt,_,ops=sc.geometry(b,kind,128)
        expected=db[kind,seed][1][128];need(size==expected[0],'output size')
        params=tiles[kind,seed]+[out,stamp,J(128),J(detail)]
        argv=(P*len(params))(*(c.addressof(x) for x in params))
        clear();zero();sync()
        if before:before()
        cu('cuEventRecord',events[0],stream)
        cu('cuLaunchKernel',targets[kind],grid,1,1,nt,1,1,total//b,stream,argv,P())
        cu('cuEventRecord',events[1],stream);cu('cuEventSynchronize',events[1])
        if after:after()
        ms=pm.F()
        cu('cuEventElapsedTime',ref(ms),*events)
        need(0<ms.value<150,'event duration')
        digest=sc.digest(read())
        need(digest==expected[1],'full output mismatch')
        z=np.frombuffer(markers(),'<u4').reshape(1360,129,4)
        state,ns,ids=sc.validate(z,expected[2],b,bool(detail))
        need(state['eligible'] and int(ns.max())<2**32,'placement')
        # Group the eight co-resident warps. Groups are ordered by their first
        # global warp occurrence, independent of the numerical hardware labels.
        groups=np.argsort(ids,kind='stable').reshape(170,8)
        groups=groups[np.argsort(groups[:,0])]
        need(np.all(ids[groups]==ids[groups[:,0],None]),'co-resident rows')
        times=ns[groups.ravel()].astype('<u4')
        marks=dict(ns=times,status=state,output=digest,ops=ops,words=size//4)
        return ms.value,marks,None
    return launch,total

def check_counts(raw,kind,key):
    n=356515840 if kind!='scalar' else 0
    expect_h=n if kind in ('fp4','h32') else 0
    rows=raw['pm']
    need(raw['completed']==raw['populated']==len(rows) and len(rows)>3,'sample count')
    need(all(len(row)==11 and all(v is not None and math.isfinite(v) and v>=0 for v in row[2:]) for row in rows),'finite counters')
    h,j,t=(sum(r[i] for r in rows) for i in (4,5,10))
    need(h==expect_h and j==n-h,'subpipe instruction total '+kind+' '+str((h,j)))
    if key=='T':need(t==n,'conventional instruction total')
    need(all(a[1]==b[0] for a,b in zip(rows,rows[1:])),'PM continuity')
    need(all(abs(r[1]-r[0]-raw['period'])<=128 for r in rows[1:]),'PM interval')
    return h,j,t

def capture(stack,api,watch,db,controls,out,arrays):
    P,U,I,S,ref=pm.P,pm.U,pm.I,pm.S,pm.ref
    driver=c.WinDLL(str(pm.SYS/'nvcuda.dll'))
    def cu(name,*args):pm.check(driver,name,*args)
    cu('cuInit',0)
    n=I()
    cu('cuDeviceGetCount',ref(n));need(n.value==1,'single card')
    for attr,expected in [(16,170),(75,12),(76,0),(10,32),(39,1536)]:
        cu('cuDeviceGetAttribute',ref(n),attr,0);need(n.value==expected,'architecture')
    api('ProfilerInitialize',pm.param(pm.Empty));stack.callback(api,'ProfilerDeInitialize',pm.param(pm.Empty))
    ctx=P()
    cu('cuDevicePrimaryCtxRetain',ref(ctx),0);stack.callback(cu,'cuDevicePrimaryCtxRelease_v2',0)
    cu('cuCtxSetCurrent',ctx);stack.callback(cu,'cuCtxSetCurrent',P())
    size=api('PmSamplingGetCounterAvailability',pm.param(pm.PmAvail,0)).f1
    availability=pm.buf(size)
    api('PmSamplingGetCounterAvailability',pm.param(pm.PmAvail,0,size,pm.ptr(availability)))
    groups={}
    for k in dict.fromkeys(k for k,_ in book()):
        try:
            groups[k]=pm.configure(api,stack,pm.ptr(availability),names(k))
            out['configs'][k]=[names(k),len(groups[k][2])]
        except RuntimeError as err:
            out['skipped'][k]=str(err)[:150]
            if k in ('T','R'):raise
    control=pm.kernels(stack,cu,controls)
    experiment,total=common_setup(stack,cu,db)
    out['shared']=total
    start=time.perf_counter_ns()
    def guard():
        v=watch.guard() or watch.read()
        need(time.perf_counter_ns()-start<45000000000,'profile time budget')
        need(v['limit']==400 and v['C']<63 and not v['flags']&232,'thermal or power condition')
        return {k:v[k] for k in ('limit','C','W','clock','util','flags')}
    def runner(case):
        tag,seed,b,detail=case
        if b==0:return control,(tag,170,8)
        def wrapped(t,grid,warp,before=None,after=None):
            need((t,grid,warp)==(tag,170*b,8//b),'case')
            return experiment(case,before,after)
        return wrapped,(tag,170*b,8//b)
    cases=list(dict.fromkeys(x for _,r in book() for x in r))
    timings={}
    for case in cases:
        guard()
        run,item=runner(case)
        timings[case]=run(*item)[0]
        need(0<timings[case]<150,'control warm-up')
        out['warms'].append([case,timings[case]])
    print('CHECKED',len(cases),'warm-ups',len(groups),'single-pass groups',flush=True)
    for stage,(key,cases) in enumerate(book()):
        if key not in groups:continue
        for case in cases:
            run,item=runner(case)
            before=guard()
            period=16000
            for attempt in range(3):
                try:
                    raw=pm.sample_pm(api,*groups[key],run,item,period,timings[case])
                    break
                except RuntimeError as e:
                    text=str(e)
                    if not text.startswith('PM resize '):raise
                    period=int(text.split()[-1])
                    need(16000<=period<=64000,'sampling grid too coarse')
            else:raise RuntimeError('sample buffer')
            after=guard()
            mark=raw.pop('marker')
            raw.pop('marker_offset')
            raw.update(stage=stage,key=key,case=case,pre=before,post=after)
            if case[2]:
                arrays['n'+str(len(out['rows']))]=mark.pop('ns')
                raw.update(mark)
            out['rows'].append(raw)
            check_counts(raw,case[0],key)
            need(0<raw['ms']<150,'event time')
        print('PROGRESS',stage,key,len(out['rows']),flush=True)
    watch.guard(force=True)
    need(watch.card==pt.quiet.health(),'setup changed')
    out['test_ns']=time.perf_counter_ns()-start

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('joint',type=Path,help='r55/joint.py')
    p.add_argument('helper',type=Path,help='k780_pm_bounded.py from the parent revision')
    p.add_argument('fixture',type=Path,help='directory containing prepared R38 DV2-Frontier, DV2-P0 and dependencies')
    p.add_argument('directory',type=Path,help='pinned inputs and 13.3.35')
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--check',action='store_true')
    group.add_argument('--device',type=Path,help='opt in with a fresh local destination')
    p.add_argument('--wait',type=int,default=100)
    args=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    load_sources(args)
    inputs=pm.verified(args.directory/'inputs',pm.INPUT)
    folder=(args.directory/'13.3.35').resolve()
    need({p.name for p in folder.glob('*.dll')}==set(pm.DLL),'library directory')
    pm.verified(folder,pm.DLL)
    db=pt.references()
    pm.check_planner()
    with os.add_dll_directory(str(folder)):
        lib=c.WinDLL(str(folder/next(iter(pm.DLL))))
        api=pm.setup_api(lib)
        for key in dict.fromkeys(k for k,_ in book()):
            with ExitStack() as temp:
                _,a,cfg=pm.configure(api,temp,None,names(key))
                need(len(a)==9,'fields')
                print('HOST',key,len(cfg))
        if args.check:return
        target=args.device
        need(not target.exists() and 5<=args.wait<=180,'new destination or timeout')
        target.mkdir()
        doc=dict(complete=False,configs={},skipped={},source=host.sha(Path(__file__)),rows=[],warms=[])
        arrays={}
        print('READY. Waiting for exclusive idle card.',flush=True)
        try:
            limit=time.monotonic()+args.wait
            while pt.quiet.competing():
                need(time.monotonic()<limit,'idle timeout')
                time.sleep(.35)
            time.sleep(1.5)
            with ExitStack() as observers:
                watch=pt.Monitor(observers)
                try:
                    watch.ready()
                    with ExitStack() as stack:capture(stack,api,watch,db,inputs,doc,arrays)
                    doc['complete']=True
                finally:
                    doc.update(samples=watch.all,rechecks=watch.rechecks,seen=watch.seen_self)
        except BaseException as e:
            doc['error']=str(e)[:256]
            raise
        finally:
            print('DEVICE RELEASED',len(doc['rows']),flush=True)
            np.savez(target/'relative.npz',**arrays)
            raw=json.dumps(doc,separators=(',',':'),allow_nan=False).encode()
            with (target/'capture.json.gz').open('xb') as f:f.write(gzip.compress(raw,compresslevel=2,mtime=0))
        print('FINISHED',len(doc['rows']),flush=True)
if __name__=='__main__':main()
