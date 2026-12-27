"""Matched synthetic sparse FP4 screening. No settings changes. Use --device NEW_FOLDER only on an idle card."""
from contextlib import ExitStack
import ctypes as c, time, gzip, sys
from wave_build import *
import k780_run36 as runner
import k780_occ36 as occ
from observed_run import Watch,utc
h=occ.h
P,U,J,ref=h.P,h.U,h.J,h.ref
CLOCK=time.perf_counter_ns
COUNTERS={'occupancy':occ.METRICS, 'tensor':h.groups['tensor']}
DLL=BASE.parent/'cadence-tools'/'13.3.35'
BLOCK=4
TAGS=list(Q)+[TAG]+list(CONFIG)
def profiler(stack):
    check({x.name for x in DLL.glob('*.dll')}==set(h.DLL),'CUPTI files')
    h.verified(DLL,h.DLL)
    stack.enter_context(os.add_dll_directory(str(DLL)))
    api=h.setup_api(c.WinDLL(str(DLL/'cupti64_2026.2.0.dll')))
    for g,names in COUNTERS.items():
        with ExitStack() as es:h.configure(api,es,None,names)
        print('CUPTI single pass',g,flush=True)
    return api

def datasets(seeds):
    check(len(seeds)==8 and len(set(seeds))==8,'distinct inputs')
    data={}
    for i in range(3):
        if not i:group=[fixture()]*4
        else:group=[fixture(s) for s in seeds[(i-1)*4:i*4]]
        (xs,meta),gold=group[0]
        data[i,False]=(xs,gold,meta['rounds'])
        mats=tuple(np.concatenate([t[0][0][k] for t in group]) for k in range(2))
        gs=np.concatenate([t[1] for t in group])
        if i:
            # Each dot is an exactly representable multiple of 1/16.
            # For all four seeds, cross-check scaling with fresh one-step reference results.
            gs*=np.float32(.25)
            for j,s in enumerate(seeds[(i-1)*4:i*4]):
                test,one=q.ref.witness(s,1)
                sl=slice(510*j,510*(j+1))
                check(all(np.array_equal(test[a],mats[a][sl]) for a in (0,1)),'input regeneration')
                check(np.array_equal(gs[sl].view('u4'),(one*ROUNDS).view('u4')),'exact reference')
        check(gs.shape==(2040,128,64) and not (gs.view('u4')==0x96969696).any(),'gold')
        data[i,True]=(mats,gs,ROUNDS if i else 1)
    spec={}
    for (k,large),(xs,y,n) in data.items():
        spec[str(k)+str(int(large))]=dict(seeds=[str(s) for s in seeds[(k-1)*4:k*4][:4 if large else 1]] if k else [],
            inputs=list(map(q.sha,xs)),output=q.sha(y),rounds=n,words=int(y.size))
        for a in [*xs,y]:a.flags.writeable=False
    return data,spec

def orders(seeds):
    rng=random.Random(wire.bind([str(s) for s in seeds]))
    order=[]
    for k in [1,2]:
        p=TAGS[:]
        rng.shuffle(p)
        order.append([p,p[::-1]])
    return order

class Batch:
    def __init__(self,v,es,source):
        self.dev=v
        xs,y,n=source
        self.inputs=[d.memory(v,es,x.nbytes,x) for x in xs]
        self.y=y
        self.n=n
        self.pad=16384
        self.stride=self.pad*2+y.nbytes
        self.mem=d.memory(v,es,BLOCK*self.stride)
        self.args=[self.inputs+[U(self.mem.value+self.pad+i*self.stride),J(n)] for i in range(BLOCK)]
        self.argv=[(P*4)(*(c.addressof(x) for x in row)) for row in self.args]
        self.host=np.empty(self.stride,np.uint8)
        # Confirm that the uploaded bytes match the independently regenerated panel buffers.
        for buf,x in zip(self.inputs,xs):
            a=np.empty_like(x)
            v.call('cuMemcpyDtoH_v2',P(a.ctypes.data),buf,c.c_size_t(a.nbytes))
            check(np.array_equal(a,x),'upload')
    def execute(self,fn,g,count,before=None,after=None):
        check(count in (1,BLOCK) and self.n in (1,g['rounds']) and g['words']==self.y.size,'geometry')
        v=self.dev
        cu=v.call
        cu('cuMemsetD8Async',self.mem,0x96,U(count*self.stride),v.stream)
        cu('cuStreamSynchronize',v.stream)
        if before:before()
        try:
            start=CLOCK()
            cu('cuEventRecord',v.start,v.stream)
            for i in range(count):
                cu('cuLaunchKernel',fn,g['grid'],1,1,g['nt'],1,1,0,v.stream,self.argv[i],None)
            cu('cuEventRecord',v.end,v.stream)
            cu('cuStreamSynchronize',v.stream)
            stop=CLOCK()
        finally:
            if after:after()
        ms=c.c_float()
        cu('cuEventElapsedTime',ref(ms),v.start,v.end)
        check(0<ms.value<1200 and 0<stop-start<1400000000,'timing sanity')
        a,pad=self.host,self.pad
        for i in range(count):
            cu('cuMemcpyDtoH_v2',P(a.ctypes.data),U(self.mem.value+self.stride*i),U(a.nbytes))
            check((a[:pad]==0x96).all() and (a[-pad:]==0x96).all(),'guard')
            check(np.array_equal(a[pad:-pad].view('u4'),self.y.view('u4').ravel()),'FP32 output mismatch')
        return dict(wall_ns=stop-start,event_ns=round(ms.value*1e6),count=count,
                    words=count*self.y.size,errors=0,canaries=True)

def run(a,images,data,plan,api,out,stack,watch):
    meter=h.meter(stack)
    begin=time.monotonic()
    def guard():
        check(time.monotonic()-begin<180,'trial duration')
        issue.guard()
        watch.check()
        z=meter()
        check(z['C']<65,'thermal')
        return z
    for _ in range(6):
        time.sleep(1)
        z=guard()
        check(z['C']<60 and z['util']<25 and z['W']<170,'not idle')
    api('ProfilerInitialize',h.param(h.Empty))
    stack.callback(api,'ProfilerDeInitialize',h.param(h.Empty))
    v=d.Device(stack)
    check(v.nsm==170 and v.attr(39)==1536,'device')
    ctx=P()
    v.call('cuCtxGetCurrent',ref(ctx))
    check(ctx.value,'context')
    length=api('ProfilerGetCounterAvailability',h.param(h.Availability,ctx)).f1
    img=h.buf(length)
    api('ProfilerGetCounterAvailability',h.param(h.Availability,ctx,length,h.ptr(img)))
    for metrics in COUNTERS.values():
        with ExitStack() as tmp:h.configure(api,tmp,h.ptr(img),metrics)
    fun={t:runner.load(v,stack,*images[t]) for t in TAGS}
    check(runner.free_bytes(v)>7*2**30,'headroom')
    cases={k:Batch(v,stack,src) for k,src in data.items()}
    check(runner.free_bytes(v)>4*2**30,'4 GiB reserve')
    out['loaded']={key:im[1]['resident_ctas'] for key,im in images.items()}
    print('RESIDENT CTA LIMITS',out['loaded'],flush=True)
    def shoot(t,k,count,phase,side=None,before=None,after=None):
        pre=guard()
        g=images[t][1]['layout']
        large=t in CONFIG
        row=cases[k,large].execute(fun[t],g,count,before,after)
        row.update(tag=t,key=str(k)+str(int(large)),phase=phase,side=side,pre=pre,post=guard())
        out['rows'].append(row)
        return row['wall_ns']/1e6
    for t in TAGS:shoot(t,0,1,'layout')
    print('ALL LAYOUTS PASSED',utc(),flush=True)
    for k,pair in enumerate(plan,1):
        for j,seq in enumerate(pair):
            for t in seq:shoot(t,k,BLOCK,'screen',j)
            print('CHECKED',k,j,utc(),flush=True)
    for name,metrics in COUNTERS.items():
        seq=[(t,images[t][1]['layout']['grid'],images[t][1]['nt']//32) for t in TAGS+TAGS[::-1]]
        index=[0]
        def measure(t,grid,warps,before,after):
            side=index[0]//len(TAGS)
            index[0]+=1
            g=images[t][1]['layout']
            check(g['grid']==grid and g['nt']==warps*32,'matched counter grid')
            return shoot(t,side+1,1,name,side,before,after)
        rec=h.capture(api,ctx,img,metrics,seq,measure,guard,True)
        out['ranges'][name]=rec
        check(rec['dropped']==0 and len(rec['raw'])==len(seq) and
              all(x['name']==label and 'counters' in x for label,x in zip(rec['planned'],rec['raw'])),'range identity')
        print('CUPTI',name,len(rec['raw']),'manual ranges, dropped',rec['dropped'],utc(),flush=True)
    guard()
    out['complete']=True

def main():
    a=r.parse(__doc__)
    images=build(a)
    seeds=fresh(8)
    plan=orders(seeds)
    data,spec=datasets(seeds)
    check(list(images)==TAGS,'image order')
    out=dict(complete=False,scored=False,scope='synthetic short screen and separate counters only',
        code={p:digest((BASE/p).read_bytes()) for p in ['wave_run.py','wave_build.py','observed_run.py']},
        seeds=list(map(str,seeds)),plan=plan,inputs=spec,images={t:m for t,(_,m) in images.items()},rows=[],ranges={})
    with ExitStack() as host:
        api=profiler(host)
        print('CPU PREPARATION PASSED',len(images),WORK,utc(),flush=True)
        if not a.device:return
        a.device.mkdir(exist_ok=False)
        print('WAITING FOR IDLE',flush=True)
        runner.wait_ready()
        try:
            with Watch(a.device/'watch.json').observe() as watch, ExitStack() as st:
                run(a,images,data,plan,api,out,st,watch)
        except BaseException as exc:
            out['complete']=False
            out['reason']=str(exc)
            raise
        finally:
            with (a.device/'waves.json.gz').open('xb') as f:
                f.write(gzip.compress(json.dumps(out,allow_nan=False).encode(),mtime=0))
            print('GPU RELEASED',utc(),flush=True)
if __name__=='__main__':main()
