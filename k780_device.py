"""Offline CUDA study. No driver settings, miner control, network or pool work.
Existing probe.py and k780_pipeline.py in this repo are dependencies. Windows x64.
Only --device runs the *synthetic* matrix loop, stripped of all proof and target code.
"""
from pathlib import Path
import sys,os,ctypes as C,hashlib,time,argparse,json,re,subprocess,random,statistics
from contextlib import ExitStack
import numpy as np
from probe import Device,ptr,u32,u64,i32,ref,THREADS,UNROLL,SYS,source,gpu
import k780_pipeline as base

def check(ok,reason):
    if not ok: raise ValueError(reason)

class Meter:
    def __init__(self,stack):
        self.lib=C.WinDLL(str(SYS/'nvml.dll'))
        check(self.lib.nvmlInit_v2()==0,'NVML init')
        stack.callback(self.lib.nvmlShutdown)
        self.handle=ptr()
        check(self.lib.nvmlDeviceGetHandleByIndex_v2(0,ref(self.handle))==0,'NVML device')
    def sample(self):
        def get(name,*args,fmt=u32):
            x=fmt()
            rc=getattr(self.lib,'nvmlDeviceGet'+name)(self.handle,*args,ref(x))
            check(rc==0,(name,rc))
            return x.value
        util=(u32*2)()
        check(self.lib.nvmlDeviceGetUtilizationRates(self.handle,ref(util))==0,'NVML utilization')
        d=dict(clock=get('ClockInfo',1),memory=get('ClockInfo',2),util=util[0],
               W=get('PowerUsage')/1000,limit=get('PowerManagementLimit')/1000,
               C=get('Temperature',0),reasons=get('CurrentClocksThrottleReasons',fmt=u64))
        check(d['limit']==400 and d['C']<70 and not (d['reasons'] & (8|32|64|128)),
              'power or thermal stop '+str(d))
        return d

def configs(all_slots=False,extended=False):
    yield 'upstream',None
    for pl in ([14]+[i for i in range(35) if i!=14] if all_slots else [14,1,3,13,20,26,34]):
        yield 'PL'+str(pl),None
    # M,N,warps per logical group,stages,register history,position of stage producer
    for tm,tn,part,reg in [(80,128,2,0),(80,128,2,1),(80,128,4,1),
                           (160,128,2,1),(80,256,2,1),(160,256,2,1),
                           (80,64,4,0),(80,256,1,0),(80,64,2,0)]:
        for stages in (1,2):
            for slot in ([0,4//part] if stages==2 else [0]):
                label=f'M{tm}N{tn}_p{part}s{stages}r{reg}i{slot}'
                yield label,(tm,tn,part,stages,reg,slot,1)
                if (tm,tn,part)==(80,128,4):
                    yield label+'_two',(tm,tn,part,stages,reg,slot,2)

    if not extended:return
    # Fixed-size 160x256 controls with the same 160 accumulators/thread as upstream.
    for stages in (1,2):
        for idx in ((0,4) if stages==1 else range(8)):
            yield f'M160N256_p1s{stages}r0i{idx}',(160,256,1,stages,0,idx,1)
            if stages==2:
                yield f'direct{idx}',(160,256,1,stages,0,idx,1)

def render(orig,label,conf,full=False):
    if conf is None:
        src=orig if label=='upstream' else base.transform(orig,3,True,int(label[2:]))
        if full: return src
        src=base.isolate(src,'write').replace('__global__ __launch_bounds__(NT, 1) void kernel(',
                                      'extern "C" __global__ __launch_bounds__(NT, 1) void probe(')
        return src,256,96272
    tm,tn,p,s,reg,slot,minb=conf
    nt=tm//80*(tn//64)*p*32
    dyn=((tm+tn)//16)*(2048+512*s)+(0 if reg else nt*64)
    params=f'constexpr int TM={tm},TN={tn},PART={p},STAGES={s},REGTRACE={reg},INSERT={slot};\n'
    body=params+f'constexpr int MINB={minb};\n'+Path(__file__).with_name('k780_split.cuh').read_text(encoding='utf8')
    if label.startswith('direct'):
        check((tm,tn,p,s,reg)==(160,256,1,2,0),'direct layout')
        # No partner warp for PART=1. Read this lane's own history directly.
        start=body.index('    __syncthreads();\n    #pragma unroll\n    for(int j=0;j<16;j++) {\n      int at=REGTRACE')
        body=body[:start]+'''    {
      unsigned values[16];
      #pragma unroll
      for(int j=0;j<16;j++) values[j]=hist[j*NT2+tid];
'''+body[body.index('      const uint32_t group='):]
    if full:
        # Keep the upstream final verifier and hit numbering, plus the existing prepare/chunk API.
        start=orig.index('      auto msg = cute::')
        verify=orig[start:orig.index('    }\n  }\n}\n\n__global__ void build_pairs',start)]
        verify=verify.replace('trace[j * NT + threadIdx.x]','values[j]')
        verify=re.sub(r'      const uint32_t group = .*?;\n','',verify)
        check(verify.count('group')==1 and 'trace[' not in verify,'verifier extraction')
        body=body.replace('      // K780_EMIT',verify.rstrip())
        src=orig[:orig.index('// The kernel body')]+body+'\n\n'+orig[orig.index('__global__ void build_pairs'):]
        src=src.replace('cudaFuncSetAttribute(kernel, cudaFuncAttributeMaxDynamicSharedMemorySize, SHARED)',
                        'cudaFuncSetAttribute(split_kernel, cudaFuncAttributeMaxDynamicSharedMemorySize, BYTES)')
        src=src.replace('kernel<<<sms, NT, SHARED, s>>>(p);','''int active = 0;
  e = cudaOccupancyMaxActiveBlocksPerMultiprocessor(&active, split_kernel, NT2, BYTES);
  if (e) return e;
  if (active < 1) return cudaErrorInvalidConfiguration;
  split_kernel<<<sms*active, NT2, BYTES, s>>>(p);''')
        check('split_kernel<<<sms*active' in src and 'K780_EMIT' not in src,'source splice')
        return src
    src=base.preamble+orig[orig.index('// Placement knobs'):orig.index('// The kernel body')]
    body=body.replace('__global__ __launch_bounds__(NT2,MINB) void split_kernel(',
                      'extern "C" __global__ __launch_bounds__(NT2,MINB) void probe(')
    body=body.replace('      // K780_EMIT','''      int warp=((y%160)/80+wr)*4+(x%256)/64+wc;
      #pragma unroll
      for(int k=0;k<16;k++) p.ids[(tile*16+k)*256+warp*32+lane]=values[k];''')
    return src+body+'\n}\n',nt,dyn

class Params(C.Structure):
    _fields_=[(t,u64) for t in ['a','b','pairs','corr']]+[(t,i32) for t in ['m','n','k']]+[
          (t,u64) for t in ['key','target','count','ids']]+[('cap',i32),('ctrl',u64),('tile0',i32),('tile1',i32)]
check(C.sizeof(Params)==104 and Params.ids.offset==72 and Params.ctrl.offset==88,'ABI')

def compile_one(lib,src,name,conf,opt,*,no_cache=False):
    code,nt,sh=render(src,name,conf)
    audit={}
    cub,log=base.compile_only(lib,code,opt,record=audit,preserve_device_flags=not no_cache)
    check(audit['unit_sha256']==hashlib.sha256(code.encode()).hexdigest(),'source identity')
    check(audit['cubin_bytes']==len(cub) and len(cub)>0,'empty or truncated image')
    get=lambda term:int(re.search(r'(\d+) '+term,log)[1])
    return cub,dict(compile_audit=audit,nt=nt,smem=sh,regs=get('registers'),stores=get('bytes spill stores'),
                 loads=get('bytes spill loads'),opt=opt,code_sha256=hashlib.sha256(code.encode()).hexdigest(),
                 warnings=sorted(set(re.findall(r'warning #(\d+)',log))))

def memory(d,es,n,data=None):
    v=u64()
    d.call('cuMemAlloc_v2',ref(v),C.c_size_t(n))
    es.callback(d.call,'cuMemFree_v2',v)
    if data is not None:
        check(data.nbytes==n and data.flags['C_CONTIGUOUS'],'host buffer')
        d.call('cuMemcpyHtoD_v2',v,ptr(data.ctypes.data),C.c_size_t(n))
    return v

def reorder(q):
    # Vectorized CPU model of the upstream 128-column greedy bank grouping.
    x=q.reshape(-1,128,4)
    blocks=len(x)
    b=np.arange(blocks)
    hist=np.zeros((blocks,16,4,8),np.int16)
    size=np.zeros((blocks,16),np.int16)
    out=np.empty_like(x)
    for j in range(128):
        col=x[:,j]%8
        v=hist[b[:,None,None],np.arange(16)[None,:,None],np.arange(4)[None,None,:],col[:,None,:]]
        delta=((v+1>np.maximum(1,hist.max(axis=3)))*[10,10,16,16]).sum(axis=2)
        ix=np.argmin(np.where(size==8,65535,delta*256+size*16+np.arange(16)),axis=1)
        out[b,ix*8+size[b,ix]]=x[:,j]
        size[b,ix]+=1
        hist[b[:,None],ix[:,None],np.arange(4),col]+=1
    check(np.all(size==8),'incomplete bank assignment')
    return out.reshape(q.shape)

class Data:
    def __init__(self,d,es,tiles,k,seed,layout='random'):
        self.d=d
        self.tiles=tiles
        self.k=k
        self.ops=2*tiles*160*256*k
        rng=np.random.default_rng(seed)
        # Rectangular tiled matrix. Every output is written.
        rows=next(r for r in (34,17,10,5,2,1) if tiles%r==0)
        m=rows*160
        n=tiles//rows*256
        def upload(q):return memory(d,es,q.nbytes,q)
        def basis(x):return rng.integers(0,64,(x//16,128,16),dtype=np.uint8)
        self.a,self.b=basis(m),basis(n)
        self.offsets=rng.integers(0,128,(k,2,2),dtype=np.uint32)
        if layout=='balanced':
            self.offsets=(self.offsets&~np.uint32(7))+(np.arange(k,dtype=np.uint32)%8)[:,None,None]
        for col in range(2):
            r=self.offsets[:,col]
            eq=r[:,0]==r[:,1]
            r[eq,1]=(r[eq,1]+8)%128
        if layout=='greedy': self.offsets=reorder(self.offsets)
        pair=np.ascontiguousarray((self.offsets[:,:,0]+(self.offsets[:,:,1]<<16))<<4)
        self.buf=np.empty((tiles,16,8,32),np.uint32)
        self.out=memory(d,es,self.buf.nbytes)
        self.ctrl=upload(np.zeros(1,np.uint32))
        self.p=Params(upload(self.a).value,upload(self.b).value,upload(pair).value,
                      upload(np.zeros(16,np.uint32)).value,m,n,k,0,0,0,self.out.value,0,self.ctrl.value,0,tiles)
        self.argv=(ptr*1)(C.addressof(self.p))
    def read(self):
        self.d.call('cuMemcpyDtoH_v2',ptr(self.buf.ctypes.data),self.out,C.c_size_t(self.buf.nbytes))
        return self.buf
    def clear(self):
        self.d.call('cuMemsetD8Async',self.out,0xa5,C.c_size_t(self.buf.nbytes),self.d.stream)
    def reference(self):
        # Independent CPU reference of tile 0, warp 0, all lanes. No PTX emulation.
        def matrix(a,q):
            x=a.astype(np.int32)
            o=self.offsets[:,q]
            return (x[:,o[:,0],:]-x[:,o[:,1],:]+64).transpose(0,2,1).reshape(-1,self.k)
        a,b=matrix(self.a[:5],0),matrix(self.b[:4],1)
        acc=np.zeros((80,64),np.int64)
        z=np.zeros((16,32),np.uint32)
        for i in range(0,self.k,128):
            acc+=a[:,i:i+128]@b[:,i:i+128].T
            v=acc.astype(np.uint32).reshape(5,2,8,8,4,2).transpose(2,4,0,1,3,5).reshape(32,-1)
            j=i//128%16
            z[j]=((z[j]<<13)|(z[j]>>19))^np.bitwise_xor.reduce(v,axis=1)
        return z

def interval(d,func,blocks,nt,sh,argv,n):
    c=d.call
    c('cuEventRecord',d.start,d.stream)
    for _ in range(n):
        c('cuLaunchKernel',func,blocks,1,1,nt,1,1,sh,d.stream,argv,None)
    c('cuEventRecord',d.end,d.stream)
    c('cuEventSynchronize',d.end)
    x=C.c_float()
    c('cuEventElapsedTime',ref(x),d.start,d.end)
    check(0<x.value<550,'unsafe elapsed interval')
    return x.value

class Loop:
    def __init__(self,d,es,cub,stats):
        self.d=d
        image_sha256=hashlib.sha256(cub).hexdigest()
        check(len(cub)==stats['compile_audit']['cubin_bytes'] and image_sha256==stats['compile_audit']['cubin_sha256'],
              'image changed before loading')
        self.func=d.jit(es,cub)
        stats['module_input_sha256']=image_sha256
        self.nt=stats['nt']
        self.sh=stats['smem']
        d.call('cuFuncSetAttribute',self.func,8,self.sh)
        active=i32()
        d.call('cuOccupancyMaxActiveBlocksPerMultiprocessor',ref(active),self.func,self.nt,C.c_size_t(self.sh))
        self.blocks=d.nsm*active.value
        a=i32()
        d.call('cuFuncGetAttribute',ref(a),4,self.func)
        check(a.value==stats['regs'] and self.blocks>0,'driver resource mismatch')
        stats.update(active=active.value,warps=active.value*self.nt//32)
    def run(self,data,n=1):
        return interval(self.d,self.func,self.blocks,self.nt,self.sh,data.argv,n)

def build(src,dll,all_slots,extra=()):
    dll=dll.resolve(strict=True)
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ.get('PATH','')
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        major,minor=i32(),i32()
        check(lib.nvrtcVersion(ref(major),ref(minor))==0,'NVRTC version')
        results={}
        for name,conf in configs(all_slots):
            cub,s=compile_one(lib,src,name,conf,'-O1')
            results[name]=(cub,s)
            print(name,s['nt'],s['smem'],s['regs'],s['stores'],s['loads'],flush=True)
            if name in extra:
                results[name+'_O3']=compile_one(lib,src,name,conf,'-O3')
    return results,f'{major.value}.{minor.value}'
def upstream(f):
    b=f.read_bytes().replace(b'\r\n',b'\n')
    check(hashlib.sha256(b).hexdigest()==base.SOURCE_SHA256,'wrong upstream revision')
    return b.decode('utf-8')

def verify(d,loops,meter):
    tests=[]
    for k in [8192,16384,32768,65536]:
        with ExitStack() as sub:
            data=Data(d,sub,4,k,780+k)
            refcpu=data.reference()
            data.clear()
            loops['upstream'].run(data)
            expect=data.read().copy()
            check(np.array_equal(refcpu,expect[0,:,0,:]),('independent reference',k,refcpu[0,:4],expect[0,0,0,:4]))
            check(np.all(np.any(expect!=0xa5a5a5a5,axis=1)),'untouched lanes')
            for j,(name,loop) in enumerate(loops.items()):
                if j%8==0:meter.sample()
                data.clear()
                loop.run(data)
                actual=data.read()
                check(np.array_equal(expect,actual),(name,k,np.count_nonzero(actual!=expect)))
                # Verify a nonzero tile start, exclusive upper bound, and the stop flag.
                data.p.tile0,data.p.tile1=1,3
                data.clear()
                loop.run(data)
                actual=data.read()
                check(np.array_equal(expect[1:3],actual[1:3]) and np.all(actual[[0,3]]==0xa5a5a5a5),(name,'range'))
                data.p.tile0,data.p.tile1=0,4
                data.clear()
                d.call('cuMemsetD8Async',data.ctrl,1,C.c_size_t(4),d.stream)
                loop.run(data)
                check(np.all(data.read()==0xa5a5a5a5),(name,'stop'))
                d.call('cuMemsetD8Async',data.ctrl,0,C.c_size_t(4),d.stream)
            tests.append(dict(K=k,profiles=len(loops),all_words=expect.size,cpu_words=refcpu.size,
                              digest=hashlib.sha256(expect.tobytes()).hexdigest(),range_ok=True,stop_ok=True))
            print(tests[-1],flush=True)
    return tests

def measure_loops(loops,data,meter,count,seed):
    log=[]
    rng=random.Random(seed)
    data.clear()
    loops['upstream'].run(data)
    expected=data.read().copy()
    # Include the same 170-SM multiple and the same input in every timed launch.
    for repeat in range(count):
        names=list(loops)
        rng.shuffle(names)
        for j,name in enumerate(names):
            if j%3==0: sample=meter.sample()
            data.clear()
            ms=loops[name].run(data)
            if repeat in (0,count-1):
                check(np.array_equal(data.read(),expected),('large output',name))
            log.append([repeat,name,round(ms,6),round(data.ops/ms/1e9,4),sample['clock'],sample['W']])
        print('loop repeat',repeat,flush=True)
    return log

def ranked(rows):
    names=sorted(set(x[1] for x in rows))
    return sorted([(round(statistics.median([x[3] for x in rows if x[1]==n]),3),n) for n in names],reverse=True)

def hold(label,run,ops,n,meter,seconds):
    # Continuous host submissions, no sleep, both event-time and end-to-end rates.
    items=[]
    start=prev=time.perf_counter()
    while prev-start<seconds:
        ms=0.0
        batches=0
        while time.perf_counter()-prev<.24 or not batches:
            ms+=run(n)
            batches+=1
        point=meter.sample()
        now=time.perf_counter()
        opsT=ops*n*batches/1e12
        items.append(dict(t=round(now-start,6),elapsed=round(now-prev,6),launches=batches*n,
                          event_ms=round(ms,6),event_T=round(opsT*1000/ms,4),
                          wall_T=round(opsT/(now-prev),4),**point))
        if len(items) in (1,4,10,20) or len(items)%40==0:
            print(label,round(now-start,2),items[-1]['event_T'],point,flush=True)
        prev=now
    return dict(label=label,per_launch_ops=ops,windows=items)

def wait_idle(meter,seconds):
    print('Waiting for idle GPU. No automatic miner control.',flush=True)
    end=time.perf_counter()+seconds
    n=0
    while time.perf_counter()<end:
        s=meter.sample()
        n=(n+1) if s['util']<25 and s['W']<170 else 0
        if n>=10:
            print('Idle check',s,flush=True)
            return s
        time.sleep(.5)
    raise RuntimeError('No idle testing window')

def save(f,out):
    tmp=f.with_suffix('.partial')
    tmp.write_text(json.dumps(out,ensure_ascii=True,indent=1)+'\n',encoding='ascii')
    tmp.replace(f)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('upstream',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--device',action='store_true')
    p.add_argument('--all-slots',action='store_true')
    p.add_argument('--seconds',type=int,choices=[15,30,45,60,90,120,300],default=60)
    p.add_argument('--repeat',type=int,choices=range(3,20),default=7)
    p.add_argument('--wait-idle',type=int,default=0)
    p.add_argument('--emit',choices=list(dict(configs(True,extended=True))),help='write a separate source copy only')
    a=p.parse_args()
    check(not a.out.exists() and not a.out.with_suffix('.partial').exists(),'choose fresh file')
    src=upstream(a.upstream)
    if a.emit:
        a.out.write_bytes(render(src,a.emit,dict(configs(True,extended=True))[a.emit],True).encode())
        return
    extra=['upstream','PL14','M80N128_p4s2r1i1_two','M80N128_p2s2r0i2','M160N256_p2s2r1i2']
    binaries,v=build(src,a.nvrtc,a.all_slots,extra)
    meta=dict(revision=base.UPSTREAM,target='sm_120a',nvrtc=v,numpy=np.__version__,stats={k:s for k,(c,s) in binaries.items()})
    if not a.device:
        save(a.out,meta)
        return
    with ExitStack() as es:
        info=gpu()
        d=Device(es)
        meter=Meter(es)
        print('preflight',meter.sample(),flush=True)
        meta.update(gpu=info['gpu'],driver=info['driver'],SMs=d.nsm,
                    smem_per_SM=d.attr(81),smem_per_CTA_optin=d.attr(97),reserved_per_CTA=d.attr(111),
                    reg_per_SM=d.attr(82),threads_per_SM=d.attr(39))
        loops={k:Loop(d,es,c,s) for k,(c,s) in binaries.items()}
        meta['verification']=verify(d,loops,meter)
        tests=quick_pure(d,es,meter)
        meta['probe_checks']=list(tests)
        save(a.out,meta)
        if not a.wait_idle:return
        check(d.nsm==170 and 1<=a.wait_idle<=900,'target-specific measurement dimensions')
        layouts={name:Data(d,es,1360,65536,6718,name) for name in ('greedy','random','balanced')}
        for l,data in layouts.items():
            data.clear()
            loops['upstream'].run(data)
            actual=data.read()[0,:,0,:].copy()
            check(np.array_equal(data.reference(),actual),('cpu reference',l))
            if l=='greedy': ordered=actual
            if l=='random': check(np.array_equal(ordered,actual),'ordering changed result')
        meta['idle']=wait_idle(meter,a.wait_idle)
        holds=meta['holds']=[]
        def one(name):
            t=tests[name]
            holds.append(hold(name,t.run,t.ops,5,meter,a.seconds))
            save(a.out,meta)
        one('u8mix-8c-8b')
        one('fp4sp-8c-8b')
        cg=meta['controls']=[]
        rng=random.Random(512)
        for i in range(9):
            order=list(tests)
            rng.shuffle(order)
            for name in order:
                t=tests[name]
                ms=t.run(6)
                s=meter.sample()
                cg.append([i,name,round(ms,6),round(6*t.ops/ms/1e9,4),s['clock'],s['W']])
        print('controls',ranked(cg),flush=True)
        save(a.out,meta)
        meta['columns']=['pass','profile','event_ms','event_TOPS','nearby_SM_MHz','nearby_W']
        meta['matrix']=dict(K=65536,tiles=1360,M=layouts['greedy'].p.m,N=layouts['greedy'].p.n,
                            seed=6718,per_launch_ops=layouts['greedy'].ops)
        trials=meta['trials']={}
        ll=loops
        for l,data in layouts.items():
            r=measure_loops(ll,data,meter,a.repeat,3180)
            trials[l]=r
            print(l,ranked(r)[:6],flush=True)
            save(a.out,meta)
            if l=='greedy':
                order=ranked(r)
                winner=order[0][1]
                split=next(n for _,n in order if n.startswith('M'))
                select=['upstream','PL14',winner,split,'M80N128_p2s1r0i0','M80N128_p2s2r0i0',
                        'M80N128_p4s2r1i1_two','M80N128_p4s2r1i1']
                ll={k:loops[k] for k in dict.fromkeys(select)}
        data=layouts['greedy']
        for label in dict.fromkeys(['upstream',winner,split]):
            loop=loops[label]
            data.clear()
            loops['upstream'].run(data)
            expected=data.read().copy()
            data.clear()
            holds.append(hold(label,lambda n:loop.run(data,n),data.ops,2,meter,
                                    min(30,a.seconds) if label!=winner else a.seconds))
            check(np.array_equal(data.read(),expected),'hold output')
            save(a.out,meta)
        meta['finish']=meter.sample()
        save(a.out,meta)
        print('complete',meta['finish'],flush=True)


def tested_ptx(mode,chains):
    # Same independent chains with FP4 sparse, FP4 dense or INT8 dense arithmetic.
    # Replace the previous store with an exact per-lane check and count good lanes.
    i8=mode.startswith('u8')
    sparse=mode=='fp4sp'
    check(mode in ('u8','u8mix','fp4','fp4sp') and chains in (4,8,16),'probe bounds')
    s=source(sparse,chains).decode('ascii')
    if i8:
        s=s.replace(f'.reg .f32 d<{4*chains}>;',f'.reg .s32 d<{4*chains}>;')
        s=re.sub(r'mov.f32 d(\d+),(\d+)\.0;',r'mov.s32 d\1,\2;',s)
        s=re.sub(r'^mma\.sync\.\S+ (\{[^}]+\}, \{a,a,a,a\}, \{b,b\}, \{[^}]+\}), .*?;$',
                 r'mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 \1;',s,flags=re.M)
        check(s.count('m16n8k32.row.col.s32')==UNROLL,'wrong INT8 op count')
    else:
        check(s.count('.e2m1.e2m1.')==UNROLL,'wrong FP4 op count')
    a,b=(0x36442a51,0x1d435b38) if mode=='u8mix' else ((0x01010101,)*2 if i8 else (0x22222222,)*2)
    mac=8*sum(x*y for x,y in zip(a.to_bytes(4,'little'),b.to_bytes(4,'little'))) if i8 else 64
    s=s.replace('.reg .pred more, leader;', '''.reg .pred more, leader, bad, good;
.reg .u32 want, initial, totalok, unused;
.reg .f32 f;
''').replace('ld.param.u32 i,[rounds];',f'ld.param.u32 i,[rounds];\nmul.lo.u32 initial,i,{mac*UNROLL//chains};')
    tail=['setp.ne.u32 bad,0,0;']
    for j in range(4*chains):
        tail.append(f'add.u32 want,initial,{j};')
        if i8: tail.append(f'setp.ne.or.s32 bad,d{j},want,bad;')
        else: tail+=['cvt.rn.f32.u32 f,want;',f'setp.neu.or.f32 bad,d{j},f,bad;']
    tail+=['not.pred good,bad;', 'bar.red.popc.u32 totalok,0,good;',
           '@leader atom.global.add.u32 unused,[base],totalok;', 'ret;', '}']
    return (s[:s.index('st.global.v4.f32')]+'\n'.join(tail)).encode('ascii'),a,b,mac

class Pure:
    def __init__(self,d,es,mode,chains,bpsm):
        code,a,b,mac=tested_ptx(mode,chains)
        self.d=d
        self.func=d.jit(es,code)
        self.a=a
        self.blocks=d.nsm*bpsm
        rounds=1536
        check(mac*rounds*UNROLL//chains+chains*4<(2**31 if mode.startswith('u8') else 2**24),'exactness')
        self.args=[d.out,u32(rounds),u32(a),u32(b),u32(0x38383838),u32(0x38383838),
                   u32(0x44444444),d.stamps]
        self.argv=(ptr*len(self.args))(*(C.addressof(x) for x in self.args))
        k={'u8':32,'u8mix':32,'fp4':64,'fp4sp':128}[mode]
        self.ops=2*16*8*k*self.blocks*(THREADS//32)*rounds*UNROLL
        self.label=f'{mode}-{chains}c-{bpsm}b'
    def run(self,n=4,wrong=False):
        self.args[2].value=0 if wrong else self.a
        c=self.d.call
        c('cuMemsetD8Async',self.d.out,0,C.c_size_t(4),self.d.stream)
        ms=interval(self.d,self.func,self.blocks,THREADS,0,self.argv,n)
        total=u32()
        c('cuMemcpyDtoH_v2',ref(total),self.d.out,C.c_size_t(4))
        check(total.value==(0 if wrong else self.blocks*THREADS*n),'incorrect probe output')
        return ms

def quick_pure(d,es,meter):
    tests={}
    for mode in ('u8','u8mix','fp4','fp4sp'):
        for ch,bpsm in [(4,4),(8,4),(8,8),(16,8),(4,8)]:
            t=Pure(d,es,mode,ch,bpsm)
            t.run(n=1,wrong=True)
            t.run(n=1)
            tests[t.label]=t
    meter.sample()
    return tests

if __name__=='__main__':main()
