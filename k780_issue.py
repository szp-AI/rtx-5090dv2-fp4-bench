"""Fixed-work, no-delay recurrence sweep. Compile by default. One CUDA device, no settings writes."""
import ctypes as C
from contextlib import ExitStack
from pathlib import Path
import os, random, re, subprocess, tempfile, time
import numpy as np
import k780_recovery as r
from k780_recovery import check, d, digest

N, COUNT, DEPTH = 170, 1048576, 8
KINDS = ('i8','fp4')
SHAPES = ('1','2','4','8','16','pair')
WARPS = (1,4,8,16)


def tools(args):
    check(not args.controller and not args.short_control, 'no controller')
    for f,h in ((args.nvrtc,r.DLL),(args.cuobjdump,r.DUMP)):
        check(digest(f.read_bytes())==h,'tool hash')
    return C.CDLL(str(args.nvrtc.resolve()))


def sass(args,cub,folder):
    file=Path(folder)/'probe.cubin'
    file.write_bytes(cub)
    body=subprocess.check_output([str(args.cuobjdump.resolve()),'--dump-sass',str(file)],timeout=25).decode('ascii','ignore')
    return [s.strip() for s in re.findall(r'/\*[\da-fA-F]+\*/\s+([^;/]+);',body)]


def arm(kind,shape):
    chains=16 if shape=='pair' else int(shape)
    mma=next(x for x in r.fixed().splitlines() if x.startswith('asm volatile("mma') and
             ('m16n8k32.' if kind=='i8' else 'm16n8k128.') in x)
    code='\n'.join(mma.replace('acc[0]',f'acc[{j//2 if shape=="pair" else j%chains}]') for j in range(32))
    return f"""
extern "C" __global__ void probe(unsigned long long* out, unsigned iters, unsigned a, unsigned b,
                   unsigned meta, unsigned scale, unsigned expected) {{
    {'int' if kind=='i8' else 'float'} acc[{chains}][4]={{}};
    unsigned sm; unsigned long long t0,t1;
    asm volatile("mov.u32 %0, %%smid;" : "=r"(sm));
    __syncthreads();
    asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(t0) :: "memory");
    #pragma unroll 1
    for (unsigned k=0;k<iters;k++) {{
        {code}
    }}
    __syncthreads();
    asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(t1) :: "memory");
    int good=1;
    #pragma unroll
    for(int i=0;i<{chains}*4;i++) good &= (acc[i/4][i%4]==expected);
    unsigned pass=__syncthreads_count(good);
    if(!threadIdx.x) {{
        out+=4*blockIdx.x;
        out[0]=sm;out[1]=pass;out[2]=t0;out[3]=t1;
    }}
}}
"""


def build(lib,args,tmp):
    cases={}
    for kind in KINDS:
        for shape in SHAPES:
            key=kind+'-'+shape
            cub,m=r.build_one(lib,arm(kind,shape),32,65536,no_cache=True)
            check(m['loads']==m['stores']==0,'spill')
            lines=sass(args,cub,tmp)
            mac=[s for s in lines if s.startswith(('IMMA.','OMMA.'))]
            rd=lambda x:int(re.search(r'\bR(\d+)',x)[1])
            names=[rd(s.split(',')[0]) for s in mac]
            src=[rd(s.split(',')[3]) for s in mac]
            check(len(names)==32,(key,names))
            m['dest'],m['src']=names,src
            m['reuse']=[next(k for k in range(1,33) if names[(i-k)%32]==v) for i,v in enumerate(src)]
            check(sum(m['reuse'])==32*(16 if shape=='pair' else int(shape)),'recursion')
            print(key,m['regs'],sorted(set(m['reuse'])),flush=True)
            cases[key]=cub,m
    return cases


def guard(gpu_pids=()):
    # Check only process basenames locally. Do not log the process table or launch/stop anything.
    k=C.WinDLL('kernel32',use_last_error=True)
    class Item(C.Structure):
        _fields_=[('size',d.u32),('usage',d.u32),('pid',d.u32),('heap',C.c_size_t),
                  ('module',d.u32),('threads',d.u32),('ppid',d.u32),
                  ('priority',C.c_long),('flags',d.u32),('name',C.c_wchar*260)]
    x=Item();x.size=C.sizeof(x)
    k.CreateToolhelp32Snapshot.restype=d.ptr
    snap=d.ptr(k.CreateToolhelp32Snapshot(2,0))
    check(snap.value!=d.ptr(-1).value,'process snapshot')
    try:
        ok=k.Process32FirstW(snap,C.byref(x))
        check(ok,'process list')
        while ok:
            check(x.pid not in gpu_pids or x.pid==os.getpid() or x.name.lower() not in ('python.exe','pythonw.exe'),'another Python GPU workload')
            check(not re.search(r'miner|^krig(?:\.|-)|^xmrig|^lolminer|^rigel\.|^k780|^ncu\.',x.name.lower()),'competing load')
            ok=k.Process32NextW(snap,C.byref(x))
        check(C.get_last_error()==18,'incomplete process list')
    finally:k.CloseHandle(snap)


def enter(es,args):
    info=d.gpu()
    check(info['gpu']=='NVIDIA GeForce RTX 5090 D v2' and info['driver']=='595.79','target')
    guard()
    meter=d.Meter(es)
    d.wait_idle(meter,args.wait)
    d.wait_idle(meter,args.wait)
    idle=d.wait_idle(meter,args.wait)
    guard()
    dev=d.Device(es)
    check(dev.nsm==N,'SMs')
    return dev,meter,dict(gpu=info['gpu'],driver=info['driver'],idle=idle)


def schedule():
    rng=random.Random(252501)
    grid=[(k+'-'+s,w) for k in KINDS for s in SHAPES for w in WARPS]
    for i in range(4):
        rng.shuffle(grid)
        for b,g in enumerate((grid,grid[::-1])):
            for key,w in g:yield 2*i+b,key,w


def collect(args,cases):
    with ExitStack() as es:
        dev,meter,out=enter(es,args)
        out.update(images={k:m for k,(_,m) in cases.items()},work=COUNT,depth=DEPTH,rows=[],validated=[])
        host=np.empty((DEPTH,N,4),'<u8')
        ptr=d.memory(dev,es,host.nbytes)
        loops={}
        for key,(cub,m) in cases.items():
            loop=d.Loop(dev,es,cub,m)
            check(loop.blocks==N,'occupancy')
            loops[key]=loop
        c=dev.call
        def trial(key,w,count,bad=False):
            loop=loops[key]
            kind,shape=key.split('-')
            val=0x01010101 if kind=='i8' else 0x22222222
            factor=32 if kind=='i8' else 64
            chains=16 if shape=='pair' else int(shape)
            args0=[d.u32(x) for x in (COUNT//(32*w),0 if bad else val,val,0x44444444,0x38383838,factor*COUNT//(w*chains))]
            targets=[d.u64(ptr.value+i*host[0].nbytes) for i in range(count)]
            vec=[(d.ptr*7)(*(C.addressof(v) for v in [p]+args0)) for p in targets]
            c('cuMemsetD8_v2',ptr,0xa5,C.c_size_t(host.nbytes))
            start=time.perf_counter_ns()
            c('cuEventRecord',dev.start,dev.stream)
            for a in vec:c('cuLaunchKernel',loop.func,N,1,1,w*32,1,1,65536,dev.stream,a,None)
            c('cuEventRecord',dev.end,dev.stream)
            c('cuEventSynchronize',dev.end)
            elapsed=time.perf_counter_ns()-start
            m=C.c_float()
            c('cuEventElapsedTime',d.ref(m),dev.start,dev.end)
            ns=round(m.value*1e6)
            check(0<ns<550000000,'event bound')
            c('cuMemcpyDtoH_v2',d.ptr(host.ctypes.data),ptr,C.c_size_t(host.nbytes))
            ids,good,t0,t1=host[:count].transpose((2,0,1))
            check(np.all(good==(0 if bad else w*32)),(key,w,bad,np.unique(good)))
            check(np.all(t1>t0) and np.all(host[count:].view('u1')==0xa5),'timestamps or guard')
            distinct=[len(np.unique(x)) for x in ids]
            return dict(key=key,w=w,ns=ns,wall=elapsed,unique=distinct,good=int(good.sum()),
                        span=(t1.max(axis=1)-t0.min(axis=1)).tolist(),meter=meter.sample())
        for key in cases:
            guard()
            for w in WARPS:
                for bad in (True,False):
                    out['validated'].append(trial(key,w,1,bad))
        print('Passed all normal and negative controls',flush=True)
        for j,(round_id,key,w) in enumerate(schedule()):
            if j%8==0:guard()
            q=trial(key,w,DEPTH)
            out['rows'].append(dict(batch=round_id,**q))
            if j%48==47:print('batch',round_id,q['meter'],flush=True)
        guard()
        r.write_new(args.device,out)


if __name__=='__main__':
    args=r.parse(__doc__)
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        cases=build(tools(args),args,tmp)
    if args.device:collect(args,cases)
