"""CPU by default. One bounded, foreground, synthetic trial on an *already idle*
RTX 5090 D v2 only if explicitly invoked. No system changes, miner controls or network.
"""
from pathlib import Path
import sys,os,ctypes as c,hashlib,json,random,time,gzip
from contextlib import ExitStack
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'DV2-Next'
def pin(p,h):
    if hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError('pinned file mismatch: '+p.name)
if not sys.flags.isolated or not sys.dont_write_bytecode:raise SystemExit('Use python -I -B')
pin(ROOT/'oracles.json','8e5c7843e970c0659cb7b16744aa7589349954c8b4c9a6ca1689d64815f9e632')
oracle=json.loads((ROOT/'oracles.json').read_text())
pin(ROOT/'fixtures.py',oracle['program'])
pin(ROOT/'cohort.py','f7f8c8f7905b24d7c0c673d7e2bedac12d73ba2a5afadc470259b3e00e264d89')
pin(OLD/'screen_once.py','64c23e49c7f7d92a0fe45b249898854994daff64c86b8918bb177144392a6ad7')
sys.path[:0]=[str(ROOT),str(OLD)]
from fixtures import need,digest,file,np,fixture,target,SETS,SPLITS,geometry,program,WARPS
from cohort import validate,relations,selftest
from screen_once import competing,ready,compute_free
from core import meter,health,SYS,P,U,I,S,J,ref,check
def protocol(seed):
    order=list(SPLITS)
    random.Random(seed).shuffle(order)
    yield 'small',1,True,order
    yield 'forward',128,False,order
    yield 'reverse',128,False,order[::-1]
    yield 'observed',128,True,order[1:]+order[:1]
def inputs(kind,seed):
    record,=[r for r in oracle['records'] if r['seed']==seed and r['kind']==kind]
    a,b,one=fixture(kind,seed)
    need([digest(q.tobytes()) for q in (a,b)]==[record['tiles'],record['desc']],'input data')
    expected={}
    for n in (1,128):
        out,head=target(one,n)
        correct=[digest(q.tobytes()) for q in (out,head)]
        need(correct==record['outputs'][str(n)],'reference')
        expected[n]=out.nbytes,correct[0],head
    return (a,b),expected
def schedule_test():
    for k in ('int8','fp4'):
        program(k)
        for seed in SETS:
            schedules=list(protocol(seed))
            need(schedules[1][-1]==schedules[2][-1][::-1],'order')
            for phase,segs,observe,order in schedules:
                need(set(order)==set(SPLITS) and len(order)==4,'complete set')
                need(len({geometry(p,k,segs)[3] for p in order})==1,'equal work')
    selftest()
def experiment(kind):
    image=program(kind)
    dst=ROOT/(kind+'-cohort.json.gz')
    need(not dst.exists(),'prior run')
    need(not competing(),'another workload present')
    identity=health()
    need(identity['name']=='NVIDIA GeForce RTX 5090 D v2' and identity['driver']=='595.79','setup')
    report=dict(kind=kind,identity=identity,script=file(Path(__file__)),image=digest(image),
        scope='short synthetic screen only, never a mining rate or sustained AI qualification',runs=[])
    with ExitStack() as es:
        readback=meter(es)
        ready(readback)
        driver=c.WinDLL(str(SYS/'nvcuda.dll'))
        def cu(name,*args):check(driver,name,*args)
        cu('cuInit',0)
        n=I()
        cu('cuDeviceGetCount',ref(n))
        need(n.value==1,'card count')
        for attr,expect in [(16,170),(75,12),(76,0)]:
            cu('cuDeviceGetAttribute',ref(n),attr,0)
            need(n.value==expect,'architecture')
        ctx=P()
        cu('cuDevicePrimaryCtxRetain',ref(ctx),0)
        es.callback(cu,'cuDevicePrimaryCtxRelease_v2',0)
        cu('cuCtxSetCurrent',ctx)
        m,fun,stream=P(),P(),P()
        cu('cuModuleLoadData',ref(m),S(image))
        es.callback(cu,'cuModuleUnload',m)
        cu('cuModuleGetFunction',ref(fun),m,b'partitioned')
        cu('cuFuncSetAttribute',fun,8,81920)
        cu('cuStreamCreate',ref(stream),1)
        es.callback(cu,'cuStreamDestroy_v2',stream)
        for p in SPLITS:
            _,threads,mem,_=geometry(p,kind,128)
            cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',ref(n),fun,threads,U(mem))
            need(n.value==p,'resident group unavailable')
        base=time.perf_counter_ns()
        used=0
        def guard():
            need(time.perf_counter_ns()-base<24*10**9 and used<1000000000,'screen budget')
            need(not competing(),'competing workload')
            info=readback()
            need(info['util']<=10 and info['W']<150 and info['C']<63,'external load or temperature')
            return info
        for seed in SETS:
            guard()
            (a,b),expected=inputs(kind,seed)
            need(compute_free(),'compute busy')
            with ExitStack() as step:
                def alloc(size):
                    need(0<size<13*1024**2,'allocation size')
                    v=U()
                    cu('cuMemAlloc_v2',ref(v),U(size))
                    step.callback(cu,'cuMemFree_v2',v)
                    return v
                def upload(arr):
                    need(arr.flags.c_contiguous,'layout')
                    addr=alloc(arr.nbytes)
                    cu('cuMemcpyHtoD_v2',addr,P(arr.ctypes.data),U(arr.nbytes))
                    return addr
                ap,bp=upload(a),upload(b)
                def protected(size):
                    pad=8192
                    owner=alloc(size+2*pad)
                    def reset():
                        cu('cuMemsetD8Async',owner,0xa5,U(size+2*pad),stream)
                    def read():
                        raw=c.create_string_buffer(size+2*pad)
                        cu('cuMemcpyDtoH_v2',raw,owner,U(size+2*pad))
                        need(raw[:pad]==raw[-pad:]==b'\xa5'*pad,'guard bytes')
                        return raw[pad:-pad]
                    return U(owner.value+pad),reset,read
                out,ro,readout=protected(expected[1][0])
                clock,rc,readclock=protected(WARPS*129*16)
                for phase,segs,observe,order in protocol(seed):
                    need(compute_free(),'other compute')
                    args=[ap,bp,out,clock,J(segs),J(int(observe))]
                    argv=(P*len(args))(*(c.addressof(v) for v in args))
                    for p in order:
                        grid,threads,mem,ops=geometry(p,kind,segs)
                        before=guard()
                        ro();rc()
                        cu('cuStreamSynchronize',stream)
                        begin=time.perf_counter_ns()
                        cu('cuLaunchKernel',fun,grid,1,1,threads,1,1,mem,stream,argv,None)
                        cu('cuStreamSynchronize',stream)
                        end=time.perf_counter_ns()
                        used+=end-begin
                        after=readback()
                        need(0<end-begin<150000000,'time cap')
                        actual=digest(readout())
                        need(actual==expected[segs][1],'output mismatch')
                        z=np.frombuffer(readclock(),'<u4').reshape(WARPS,129,4)
                        status,ns,ids=validate(z,expected[segs][2],p,observe)
                        row=dict(seed=seed,phase=phase,requested=p,threads=threads,grid=grid,
                                mem=mem,ops=ops,start_ns=begin-base,wall_ns=end-begin,
                                before=before,after=after,output=actual,placement=status,
                                ids=ids.tolist(),markers_ns=ns.tolist())
                        if phase=='observed' and status['eligible']:row['overlap']=relations(ns,ids,p)
                        report['runs'].append(row)
                        # Stop this probe if the intended placement is unsupported.
                        if not status['eligible']:
                            report['stop']='Ineligible placement. No timing inference.'
                            return report,dst
        need(identity==health(),'device changed')
        report.update(session_ns=time.perf_counter_ns()-base,complete=True)
    return report,dst
if __name__=='__main__':
    schedule_test()
    if len(sys.argv)==1:
        print('CPU only. Equal work and schedule controls passed.')
    elif len(sys.argv)==3 and sys.argv[1]=='--screen' and sys.argv[2] in ['int8','fp4']:
        summary,path=experiment(sys.argv[2])
        with path.open('xb') as f:f.write(gzip.compress(json.dumps(summary,allow_nan=False).encode(),3,mtime=0))
    else:raise ValueError('invalid option')

