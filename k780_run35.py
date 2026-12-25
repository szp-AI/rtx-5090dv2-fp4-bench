"""R35 controller for an independently paused, exclusive GPU. Compile-only by default."""
from k780_build35 import *
from k780_run32 import device_free,Case,load,energy,PAD
from k780_run34 import wait_ready
from contextlib import ExitStack
import time,subprocess,threading,sys,math
clock=time.perf_counter_ns
def save(root,name,obj):
    r.write_new(root/(name+'.json.gz'),obj)

def tmpread(dev,addr,n):
    x=np.empty(n,'u1')
    dev.call('cuMemcpyDtoH_v2',d.ptr(x.ctypes.data),d.u64(addr),C.c_size_t(n))
    return x

def words(c,truth):
    ((q,n,h),)=c.bufs
    check(truth.nbytes==n,'reference length')
    x=tmpread(c.dev,q.value,n+2*PAD)
    check(np.all(x[:PAD]==0x96) and np.all(x[-PAD:]==0x96),'output canaries')
    got=x[PAD:-PAD].view('<u4')
    target=truth.view('<u4').ravel()
    # The reused trajectory buffer alternates between sentinel, half- and full-grid references.
    if hasattr(c,'marks'):h=cpu.sha(target)
    else:check(h==cpu.sha(target),'frozen output')
    neq=np.flatnonzero(target!=got)
    return dict(words=len(target),errors=len(neq),first=neq[:8].tolist(),got=cpu.sha(got),expected=h,
                passed=bool(not len(neq) and cpu.sha(got)==h))

def scalar_ref(steps,fp=False):
    ix=np.arange(510*128,dtype='<u4')+7
    if fp:
        check(int(ix.max())+steps<2**24,'exact scalar control')
        return (ix+steps).astype('<f4').view('<u4')
    a,b=1664525,1013904223
    u,v=1,0
    while steps:
        if steps&1:u,v=(a*u)&0xffffffff,(a*v+b)&0xffffffff
        a,b=(a*a)&0xffffffff,(a*b+b)&0xffffffff
        steps>>=1
    return ix*np.uint32(u)+np.uint32(v)

def estimate(t,lo=50000,hi=260000):
    # OMMA per ns per SM, with a uniform-within-chunk approximation for rate calibration.
    # Long gaps are measured from the original markers, never from this interpolation.
    a=t[:-1];dt=np.diff(t,axis=0)
    def work(tick):return float(np.clip((tick-a)/dt,0,1).sum())
    return (work(hi)-work(lo))/(hi-lo)/170

class Test:
    def __init__(self,args,es,bins):
        self.root=args.device
        self.root.mkdir()
        self.start=clock()
        self.meter=d.Meter(es)
        info=d.gpu()
        check(info['gpu']=='NVIDIA GeForce RTX 5090 D v2' and info['driver']=='595.79','identity')
        self.status()
        device_free()
        self.idle=d.wait_idle(self.meter,args.wait)
        self.dev=d.Device(es)
        check(self.dev.nsm==170,'sm')
        self.fn={t:load(self.dev,es,b,m) for t,(b,m) in bins.items()}
        self.im={t:m for t,(b,m) in bins.items()}
        print('Active CTA limits',{t:m['resident_ctas'] for t,m in self.im.items()},flush=True)
        for t,m in self.im.items():
            check(m['resident_ctas']==(1 if m['kind']=='k' or m['entry']=='fine' else 3),'active CTA '+t)
        self.meta=dict(images=self.im,idle=self.idle,sm=170,driver=info['driver'],gpu=info['gpu'],
            power_limit=400,clock_setting='unchanged',qseeds=QSEEDS,seeds=SEEDS,
            miner=False,acceptance=False,power_budget_pass=None,energy_valid=False)
        save(self.root,'manifest',self.meta)
    def now(self):return clock()-self.start
    def status(self):
        check(self.now()<300*10**9,'elapsed time limit')
        issue.guard()
        return [self.now(),self.meter.sample()]
    def measure(self,c,tag):
        c.clear()
        self.dev.call('cuCtxSynchronize')
        a=self.now()
        ns=c.batch(self.fn[tag],self.im[tag],1)
        self.dev.call('cuCtxSynchronize')
        return a,self.now(),ns

    def functional(self,q,edges):
        def trial(tag,host,gold,name):
            with ExitStack() as es:
                c=Case(self.dev,es,host)
                c.clear()
                c.batch(self.fn[tag],self.im[tag],1)
                result=words(c,gold)
                return dict(tag=tag,case=name,inputs=c.m['inputs'],**result)
        out=[]
        def record(v):
            out.append(v)
            if not v['passed']:
                save(self.root,'failed',out)
                print('FAILED readback',v['tag'],v['case'],v['errors'],v['first'],flush=True)
                raise ValueError('readback')
        self.status()
        record(trial('q16',*q[0],'layout'))
        print('q16 layout OK',out[-1]['words'],flush=True)
        record(trial('q0',*q[0],'layout'))
        for j,(lab,host,truth) in enumerate(edges):
            check(host[1]['grid']==[1,1] and host[1]['k']==65536 and host[1]['n']==256,'edge profile')
            if lab['tag']=='edge2047':
                check(host[1]['lo']==204 and host[1]['hi']==205 and host[1]['m']==32768
                   and truth.size==880640 and host[0][0].nbytes==32800*128,'edge size')
            if j%16==0:self.status()
            record(trial(lab['tag'],host,truth,lab))
        check(len(out)==205,'C2 count')
        save(self.root,'checks',out)
        print('C2 readback OK',len(out)-2,flush=True)
        return True
    def screen(self,q):
        checks=[];rows=[]
        def run(tag,j,host,truth,count,stage):
            pre=self.status()
            with ExitStack() as es:
                c=Case(self.dev,es,host)
                for k in range(-1,count):
                    a,b,dt=self.measure(c,tag)
                    v=words(c,truth)
                    item=dict(j=j,k=k,tag=tag,phase=stage,inputs=c.m['inputs'],pre=pre,post=self.meter.sample(),**v)
                    if not v['passed']:
                        save(self.root,'q_error',dict(checks=checks,failed=item))
                        raise ValueError('readback')
                    if k==-1:checks.append(item)
                    else:
                        check(dt>=10**7 and b-a>=10**7,'short q')
                        stats=q35.totals(tag,c.m['rounds'])
                        check(stats['words']==v['words'],'output length')
                        rows.append(dict(item,start=a,end=b,event_ns=dt,**stats))
                    pre=[self.now(),item['post']]
        def speed(tag):
            z=[x for x in rows if x['tag']==tag]
            return sum(x['ops'] for x in z)/sum(x['end']-x['start'] for x in z)/1000
        for j,(host,truth) in enumerate(q[1:]):
            run('q16',j,host,truth,5,'gate')
        mean=speed('q16')
        go=2189<=mean<=2312
        print('q16 gate',round(mean,3),'q5 enabled',go,flush=True)
        if go:
            run('q5',-1,*q[0],0,'layout')
            for j,(host,truth) in enumerate(q[1:]):
                tags=['q0','q5','q16']
                random.Random(QSEEDS[j]).shuffle(tags)
                for tag in tags+tags[::-1]:
                    run(tag,j,host,truth,1,'joint')
        else:
            for j,(host,truth) in enumerate(q[1:]):
                run('q0',j,host,truth,3,'control')
        save(self.root,'q',dict(checks=checks,rows=rows,gate=mean,enabled=go))
        print('q0 control',round(speed('q0'),3),flush=True)

    def bundle(self,es,panels,truth):
        dev=self.dev
        c=Case(dev,es,(panels,dict(kind='fp',grid=[1020,1],rounds=1024,outputs=[(truth.nbytes,cpu.sha(truth))])))
        c.original=list(c.args)
        c.marks=d.memory(dev,es,4080*33*3*8)
        c.side=d.memory(dev,es,510*128*4)
        c.truth=truth
        c.input_hash=list(map(cpu.sha,panels))
        return c
    def once(self,c,name,rep=8,loops=0,mode=0,lead=0,j=-1,store=True,rest=True):
        tag=name if name in ('anchor','bare','i32','f32') else 'paced'
        base=tag in ('anchor','bare')
        c.m['grid']=[1020 if base else 510,1]
        args=c.original[:3]
        if base:args=args+[d.u32(1024)]+([c.marks] if tag=='anchor' else [])
        else:args=args+[d.u32(rep),c.marks,c.side,d.u32(loops),d.u32(mode),d.u32(lead),d.u32(0x3f800000)]
        c.argv=(d.ptr*len(args))(*(C.addressof(a) for a in args))
        dev=self.dev
        markbytes=4080*33*3*8 if base else 2040*34*3*4
        dev.call('cuMemsetD8Async',c.marks,255,C.c_size_t(markbytes),dev.stream)
        dev.call('cuMemsetD8Async',c.side,255,C.c_size_t(510*128*4),dev.stream)
        c.clear()
        dev.call('cuCtxSynchronize')
        pre=self.status()
        if rest:time.sleep(.05)
        start=self.now()
        ns=c.batch(self.fn[tag],self.im[tag],1)
        dev.call('cuCtxSynchronize')
        end=self.now()
        post=self.meter.sample()
        rec=dict(name=name,tag=tag,j=j,rep=rep,loops=loops,mode=mode,lead=lead,start=start,end=end,
            event_ns=ns,inputs=c.input_hash,pre=pre,post=post,rounds=1024 if base else 256*rep,
            seed=SEEDS[j+1])
        if base:
            rec.update(words(c,c.truth))
            check(rec['passed'],'anchor result')
            rec.update(ops=1020*128*64*128*4*1024)
            if tag=='bare':return rec
        raw=tmpread(dev,c.marks.value,markbytes)
        if base:
            a=raw.view('<u8').reshape(1020,4,33,3).transpose(3,2,0,1).astype('i8')
            a[1]-=a[1].min()
            a[2]-=a[2,:1].copy()
        else:
            a=raw.view('<u4').reshape(510,4,34,3).transpose(3,2,0,1).astype('i8')
            a[1]=(a[1]-a[1,0,0,0]+2**31)%2**32-2**31
            a[1]-=a[1].min()
            a[2]=(a[2]-a[2,:1].copy())%2**32
        ids,t,clk=a
        check(np.max(ids)<4096 and np.all(ids==ids[0:1,:,:1]) and np.max(t)<10**8 and np.max(clk)<5*10**8,'path')
        check((np.diff(t,axis=0)[0 if base else 1:]>0).all() and (np.diff(clk,axis=0)>0).all(),'timer')
        check((np.diff(t,axis=0)>=0).all(),'ordering')
        sm=ids[0,:,0]
        active=(sm>=0) if mode==0 else (sm%2==mode-1) if mode in (1,2) else (sm<0)
        rec.update(sm_count=len(np.unique(sm)),active_ctas=int(active.sum()),tensor_sms=len(np.unique(sm[active])),
                   start_spread=int(t[0].max()),span=int(t[-1].max()))
        if not base:
            expected=np.full(c.truth.shape,0xa5a5a5a5,'<u4')
            if tag=='paced':
                expected[:510]=np.where(active[:,None,None],c.truth[:510]*(rep/4),0).astype('<f4').view('<u4')
            rec.update(words(c,expected))
            check(rec['passed'],'paced FP output')
            got=tmpread(dev,c.side.value,510*128*4).view('<u4')
            it=loops*32*32
            want=scalar_ref(lead*32+it*(rep if mode==0 else 1),tag=='f32')
            if mode in (1,2):want=np.where(np.repeat(active,128),scalar_ref(0),want)
            check(np.array_equal(got,want),'scalar result '+name)
            rec.update(side=cpu.sha(got),ops=int(active.sum())*128*64*128*4*256*rep)
        rec['early']=estimate(t[(0 if base else 1):,active,:])*8*32*(4 if base else rep)
        if store:
            check(len(np.unique(sm))==170,'SM coverage')
            b=a.astype('<u4').tobytes()
            rec.update(shape=list(a.shape),sha256=digest(b))
            with (self.root/(str(j)+'_'+name+'.bin')).open('xb') as f:f.write(b)
        return rec

    def calibrate(self,c):
        pilots=[]
        def pilot(*args):
            v=self.once(c,*args,store=False)
            pilots.append(v)
            return v
        control=np.median([pilot('full')['early'] for _ in range(3)])
        config={'anchor':(),'bare':(),'full':()}
        for t in ('i32','f32'):
            n=768
            for _ in range(2):
                v=pilot(t,1,n,3)
                n=min(3900,max(10,round(n*2000000/v['span'])))
            config[t]=(1,n,3)
        n=config['i32'][1]
        config.update(even=(8,n,1),odd=(8,n,2),prefix=(8,0,0,min(4096,round(n*3.2))))
        for name,rep,ratio in [('half',4,.50),('middle',5,.68)]:
            lo,hi=0,max(n//rep*2,32)
            vals=[]
            for k in range(7):
                m=(lo+hi)//2
                v=pilot(name,rep,m,0)
                u=v['early']/control
                vals.append((abs(u-ratio),m))
                if u>ratio:lo=m+1
                else:hi=m
            config[name]=(rep,min(vals)[1],0)
        save(self.root,'pilot',dict(rows=pilots,config=config))
        print('Calibration',control,config,flush=True)
        return config

    def timing(self,panels):
        with ExitStack() as es:
            config=self.calibrate(self.bundle(es,*panels[0]))
        for j,seq in enumerate(order()):
            device_free()
            rows=[]
            with ExitStack() as es:
                c=self.bundle(es,*panels[j+1])
                for tag in seq:rows.append(self.once(c,tag,*config[tag],j=j))
            save(self.root,'panel'+str(j),rows)
            print('Trace',j+1,[(v['name'],round(v['event_ns']/1e3),round(v.get('early',0),3)) for v in rows] if not j else '',flush=True)

    def run(self,prepared):
        q,edges,panels=prepared
        errors=[];mon=[];done=threading.Event()
        def sample_dmon():
            cmd=[str(d.SYS/'nvidia-smi.exe'),'dmon','-s','puc','-d','1','-c','5']
            try:
                while not done.is_set():
                    start=self.now()
                    out=subprocess.check_output(cmd,timeout=12,creationflags=0x08000000)
                    mon.append(dict(start=start,end=self.now(),lines=out.decode('ascii').splitlines()))
            except Exception as e:errors.append(str(type(e)))
        th=threading.Thread(target=sample_dmon,daemon=True)
        th.start()
        a,base,delay=energy(self.meter)
        start=self.status()
        try:
            try:
                if q is not None:
                    self.functional(q,edges)
                    self.screen(q)
            except ValueError as e:
                if str(e)!='readback':raise
                print('No q score. Continuing independent FP4/INT32 timing only.',flush=True)
            device_free()
            if panels is not None:self.timing(panels)
            device_free()
        finally:
            done.set()
            b,after,delay2=energy(self.meter)
            end=[self.now(),self.meter.sample()]
            th.join(13)
            save(self.root,'power',dict(start=start,end=end,energy_elapsed_ns=b-a,delta_mJ=after-base,
                energy_calls=2,latency_ns=[delay,delay2],valid_energy=False,dmon=mon,errors=errors))
        check(not errors and mon,'monitor')
        print('ALL SAVED',round(self.now()/1e9,2),flush=True)

def main():
    trace_only='--trace-only' in sys.argv
    if trace_only:sys.argv.remove('--trace-only')
    gate_only='--gate-only' in sys.argv
    if gate_only:sys.argv.remove('--gate-only')
    check(not (gate_only and trace_only),'select just one stage')
    args=r.parse(__doc__)
    bins=compile35(args)
    if not args.device:return
    if trace_only:
        def one(s):
            x,y,_=cpu.sparse(s,1024)
            check(np.max(abs(y[0]))*32<2**24,'exact products')
            return x,y[0]
        prepared=(None,None,[one(s) for s in SEEDS])
    else:
        prepared=material()
        if gate_only:prepared=(prepared[0],prepared[1],None)
    check(not args.controller and not args.short_control,'standard run only')
    print('READY FOR IDLE',flush=True)
    wait_ready()
    with ExitStack() as es:Test(args,es,bins).run(prepared)

if __name__=='__main__':main()
