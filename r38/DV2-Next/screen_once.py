"""Default is a CPU fixture audit. An explicit --trial is needed for a bounded
synthetic screen on an idle D v2. No mining, network, device settings or scheduler.
No timing from this file can be used as a 24-hour or 30-minute acceptance result.
"""
from pathlib import Path
import sys,os,ctypes as c,hashlib,time,json,random,subprocess,argparse
from contextlib import ExitStack
HERE=Path(__file__).resolve().parent
def require(v,msg):
    if not v:raise RuntimeError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
OLDER=HERE.parent/'DV2-Run'
require(sys.flags.isolated and sys.dont_write_bytecode,'run with python -I -B')
require(sha(OLDER/'core.py')=='080f27eb73a876fb840a37dcc0f0882ceab719e80ef2bc63d5bae5838a56eb90','helper')
require(sha(HERE/'build2.json')=='b38426da54e1fbd5636ab1b76318562dc2afcd539207b78da2ce4453d9e6877b','build record')
require(sha(HERE/'checks2.json')=='0983bd0dc683fa281d8f4420ad4ad1c0b1e0ad5da6817066d8be82e980c8a0a4','model record')
build=json.loads((HERE/'build2.json').read_text())
model=json.loads((HERE/'checks2.json').read_text())
for k,v in (build['files']|model['scripts']).items():require(sha(HERE/k)==v,k)
sys.path[:0]=[str(HERE),str(OLDER)]
import operands as op
from prepare import INT,FP,M,N,render,digest
from core import SYS,health,meter,check,P,U,J,I,S,ref
def filtered():
    seen=set()
    choices=dict(integer=[],sparse=[])
    for name in list(INT)+list(FP):
        image=build['records'][name]['cubin_sha256']
        if image in seen:continue
        if model['eligible'].get(name)!=image:continue
        choice='integer' if name in INT else 'sparse'
        choices[choice].append(name)
        seen.add(image)
    require(choices=={'integer':['base160','base128','flip32','flip64','planar32','planar64','planar128','planarOwn'],
                      'sparse':['rows4','snake4','rows2','snake2','rows8','snake8']},'unexpected shortlist')
    return choices
def schedule(kind):
    names=filtered()[kind]
    yield 'control',800171,2,384 if kind=='integer' else 17,names
    for root in [900499,542031]:
        # Equal total work and full CTA counts divisible by 170 for each shape.
        count,size=(170,65536) if kind=='integer' else (1020,1024)
        order=list(names)
        random.Random(root).shuffle(order)
        for seq in [order,order[::-1]]:yield 'screen',root,count,size,seq
def specs(name,z,k):
    conf=build['records'][name]
    if name in INT:
        m,n=INT[name][:2]
        grid=(N//n,M//m,z)
        work=2*z*M*N*k
        require(128<=k<=65536 and k%128==0 and 0<z<=170,'K')
        require(work==grid[0]*grid[1]*grid[2]*8*(k//32)*conf['opsites']['IMMA']*
                (2*16*8*32)//INT[name][3],'integer operations')
        stride=M*N*4
    else:
        grid=(z,1,1)
        work=2*z*128*64*256*k
        require(0<z<=1020 and 0<k<=1024,'FP4 size')
        require(work==z*4*k*conf['opsites']['OMMA']*(2*16*8*128),'sparse operations')
        stride=128*64*4
    return grid,work,stride
def fixture(kind,seed,z,k):
    if kind=='integer':
        arrays,refhash=op.int_fixture(seed,z,k,seed==800171)
    else:
        # Chunk the independent CPU expansion, with new data for each chunk.
        arrays=[op.np.empty((z,2,16,32,4),'<u4'),op.np.empty((z,2,10),'<u4')]
        refhash=[]
        for start in range(0,z,24):
            n=min(z-start,24)
            data,checks=op.fp_fixture(seed+start,n,k)
            for t,q in zip(arrays,data):t[start:start+n]=q
            refhash.extend(checks)
    require(len(set(refhash))==z and all(a.flags.c_contiguous for a in arrays),'fixture')
    require(sum(x.nbytes for x in arrays)<76*1024**2,'input budget')
    return arrays,refhash
def verify_slice(blob,expected):
    require(digest(blob)==expected,'wrong output')
def dry():
    for kind,names in filtered().items():
        schedule_data=list(schedule(kind))
        for phase,seed,z,k,order in schedule_data:
            sets=set()
            for n in order:
                gr,work,stride=specs(n,z,k)
                if phase=='screen':require(gr[0]*gr[1]*gr[2]%170==0,'grid partial wave')
                sets.add((work,stride))
                require(sha(HERE/'bin'/(n+'.cubin'))==model['eligible'][n],'image')
                require(stride*z<320*1024**2,'output budget')
            require(len(sets)==1,'different work')
        for ix in [1,3]:
            require(schedule_data[ix][-1]==schedule_data[ix+1][-1][::-1],'order')
        # Verify both independent full-size screen workloads using CPU references.
        for phase,seed,z,k,order in schedule_data[::2]:
            data,answer=fixture(kind,seed,z,k)
            print(kind,phase,z,k,'CPU fixture',digest(''.join(answer).encode())[:20],len(names))
            del data
    try:verify_slice(b'wrong',digest(b'expected'))
    except RuntimeError:pass
    else:raise RuntimeError('bad output accepted')
def competing():
    # No command lines or owner data. Inspect only executable names, never log them.
    class Entry(c.Structure):
        _fields_=[('size',J),('usage',J),('pid',J),('heap',U),('mid',J),('threads',J),
                  ('parent',J),('prio',I),('flags',J),('name',c.c_wchar*260)]
    lib=c.WinDLL('kernel32.dll')
    snap=lib.CreateToolhelp32Snapshot
    snap.restype=P
    h=snap(2,0)
    require(h not in (P(-1).value,None),'process list unavailable')
    try:
        t=Entry()
        t.size=c.sizeof(Entry)
        has=lib.Process32FirstW(P(h),ref(t))
        require(has,'no task data')
        while has:
            n=t.name.lower()
            if t.pid!=os.getpid() and (any(s in n for s in ('miner','ncu.exe','nsys','llama','nvcc','furmark','occt','comfyui','ollama'))
                or n.startswith(('python','t-rex','rigel','hashcat','bpm.exe','cuda','blender','torch'))):
                return True
            has=lib.Process32NextW(P(h),ref(t))
        require(lib.GetLastError()==18,'incomplete task scan')
        return False
    finally:lib.CloseHandle(P(h))
def compute_free():
    rows=subprocess.run([str(SYS/'nvidia-smi.exe'),'--query-compute-apps=pid','--format=csv,noheader,nounits'],
                        capture_output=True,text=True,timeout=5,check=True).stdout
    for v in rows.splitlines():
        if not v.strip():continue
        if not v.strip().isdigit() or int(v)!=os.getpid():return False
    return True
def idle(z):
    return z['util']==0 and z['W']<90 and z['C']<60 and z['limit']==400
def ready(sample):
    require(not competing() and compute_free(),'busy, skipped')
    for _ in range(8):
        require(idle(sample()),'device not idle, skipped')
        time.sleep(.4)
    require(not competing() and compute_free(),'workload changed, skipped')
def test(kind):
    # No automatic retries. Use a fresh result only. Never query a pool.
    result=HERE/(kind+'-screen.json')
    require(not result.exists(),'already screened')
    require(not competing(),'workload present')
    idn=health()
    require(idn['name']=='NVIDIA GeForce RTX 5090 D v2' and idn['driver']=='595.79','different device or driver')
    images={}
    for name in filtered()[kind]:
        blob=(HERE/'bin'/(name+'.cubin')).read_bytes()
        require(digest(blob)==model['eligible'][name],'binary mismatch')
        images[name]=blob
    output=dict(scope='brief isolated synthetic trials with pauses for every output check, not acceptance',
        identity=idn,kind=kind,images={n:digest(b) for n,b in images.items()},runner=sha(Path(__file__)),
        intervals=[],complete=False)
    with ExitStack() as clean:
        sample=meter(clean)
        ready(sample)
        dll=c.WinDLL(str(SYS/'nvcuda.dll'))
        def cu(name,*args):check(dll,name,*args)
        cu('cuInit',0)
        num=I()
        cu('cuDeviceGetCount',ref(num))
        require(num.value==1,'GPU count')
        for key,val in [(16,170),(75,12),(76,0)]:
            cu('cuDeviceGetAttribute',ref(num),key,0)
            require(num.value==val,'wrong SM')
        ctx=P()
        cu('cuDevicePrimaryCtxRetain',ref(ctx),0)
        clean.callback(cu,'cuDevicePrimaryCtxRelease_v2',0)
        cu('cuCtxSetCurrent',ctx)
        stream=P()
        cu('cuStreamCreate',ref(stream),1)
        clean.callback(cu,'cuStreamDestroy_v2',stream)
        functions={}
        for name,blob in images.items():
            mod,fun=P(),P()
            cu('cuModuleLoadData',ref(mod),S(blob))
            clean.callback(cu,'cuModuleUnload',mod)
            cu('cuModuleGetFunction',ref(fun),mod,b'basis' if kind=='integer' else b'dual')
            s=build['records'][name]
            if s['dynamic']>49152:cu('cuFuncSetAttribute',fun,8,s['dynamic'])
            cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',ref(num),fun,s['threads'],U(s['dynamic']))
            require(1<=num.value<=4,'occupancy')
            functions[name]=(fun,s['threads'],s['dynamic'],num.value)
        start=time.perf_counter_ns()
        output['start_utc']=time.strftime('%Y-%m-%dT%H-%M-%SZ',time.gmtime())
        elapsed_gpu=0
        def gate():
            require((time.perf_counter_ns()-start)<28*10**9 and elapsed_gpu<1_500_000_000,'screen budget')
            require(not competing(),'external job started')
            v=sample()
            require(v['util']<=10 and v['W']<170 and v['C']<63,'external load or thermal guard')
            return v
        for phase,seed,z,k,order in schedule(kind):
            gate()
            arrays,expected=fixture(kind,seed,z,k)
            with ExitStack() as es:
                def alloc(n):
                    require(0<n<=320*1024**2,'size')
                    p=U()
                    cu('cuMemAlloc_v2',ref(p),U(n))
                    es.callback(cu,'cuMemFree_v2',p)
                    return p
                args=[]
                for arr in arrays:
                    p=alloc(arr.nbytes)
                    cu('cuMemcpyHtoD_v2',p,P(arr.ctypes.data),U(arr.nbytes))
                    args.append(p)
                _,_,stride=specs(order[0],z,k)
                size=stride*z
                guard=8192
                base=alloc(size+2*guard)
                target=U(base.value+guard)
                args.extend([target,J(k)])
                argv=(P*len(args))(*(c.addressof(a) for a in args))
                def read(offset,length):
                    b=c.create_string_buffer(length)
                    cu('cuMemcpyDtoH_v2',b,U(base.value+offset),U(length))
                    return b.raw
                require(compute_free(),'other compute job')
                for name in order:
                    g,ops,s=specs(name,z,k)
                    require(s==stride,'stride')
                    fun,t,sh,occ=functions[name]
                    before=gate()
                    cu('cuMemsetD8Async',base,0x99,U(size+2*guard),stream)
                    cu('cuStreamSynchronize',stream)
                    t0=time.perf_counter_ns()
                    cu('cuLaunchKernel',fun,*g,t,1,1,sh,stream,argv,None)
                    cu('cuStreamSynchronize',stream)
                    t1=time.perf_counter_ns()
                    elapsed_gpu+=t1-t0
                    after=sample()
                    require(0<t1-t0<250_000_000,'launch duration')
                    require(read(0,guard)==read(guard+size,guard)==b'\x99'*guard,'guard mismatch')
                    for item,h in enumerate(expected):verify_slice(read(guard+item*stride,stride),h)
                    output['intervals'].append(dict(phase=phase,name=name,seed=seed,z=z,k=k,
                        wall_ns=t1-t0,offset_ns=t0-start,ops=ops,grid=g,occupancy_bound=occ,
                        checks=len(expected),expected=digest(''.join(expected).encode()),before=before,after=after))
            del arrays
        require(health()==idn,'environment changed')
        output.update(complete=True,full_session_ns=time.perf_counter_ns()-start)
    with result.open('x',encoding='ascii') as file:json.dump(output,file,indent=1)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--trial',choices=['integer','sparse'])
    options=p.parse_args()
    if options.trial:test(options.trial)
    else:dry()

