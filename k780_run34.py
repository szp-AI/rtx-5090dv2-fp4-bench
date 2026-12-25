"""R34. Compile only without --device. No mining, pool control, frequency or power writes."""
from k780_build34 import (build,hosts,check,issue,d,r,C,np,cpu,random,json,SEEDS,FP)
from k780_build34 import MM,SCAN,GAPS,D,REF,Path,digest
from k780_run33 import clock,Sensors,load,Case,device_free,ExitStack,time,sys
import base64,subprocess,contextlib,os,hashlib,threading
SIG=Path(__file__).resolve().parent.parent/'r34-signal'
ARMS=MM+('m0x','m3x','m10x','narrow','wide')
MODES=('host','quiet','int32')

def palindrome(seq,rng):
    a=list(seq);rng.shuffle(a)
    return a+a[::-1]

def wait_ready():
    until=clock()+300*10**9
    while True:
        try:issue.guard();break
        except ValueError as ex:
            if str(ex)!='competing load' or clock()>until:raise
            time.sleep(.4)

@contextlib.contextmanager
def optional_lock(armed):
    active=False
    if armed:
        check((SIG/'ready').is_file() and not any((SIG/x).exists() for x in ('go','active','stop','done','error')),'signal state')
        (SIG/'go').touch(exist_ok=False)
    try:
        if armed:
            deadline=clock()+12*10**9
            while not (SIG/'active').exists():
                check(clock()<deadline and not (SIG/'done').exists(),'no clock acknowledgement')
                time.sleep(.1)
            active=True
        yield active
    finally:
        if armed:
            (SIG/'stop').touch()
            until=clock()+10*10**9
            while not (SIG/'done').exists() and clock()<until:time.sleep(.1)
            check((SIG/'done').exists() and not (SIG/'error').exists(),'verify clock reset')
            print('clock controller done',flush=True)

class Bench:
    def __init__(self,args,stack,bins,host):
        self.stack=stack
        self.args=args
        self.bins=bins
        self.host=host
        self.stem=args.device
        check(not self.stem.exists(),'new directory')
        self.stem.mkdir()
        info=d.gpu()
        check(info['gpu']=='NVIDIA GeForce RTX 5090 D v2' and info['driver']=='595.79','target')
        self.meter=d.Meter(stack)
        self.s=Sensors(self.meter)
        self.meta=dict(schema=34,limit=400,sm=170,gpu=info['gpu'],driver=info['driver'],
            telemetry=['energy_ns','energy_mJ','energy_query_ns','instant_ns','instant_mW','clock_ns','SM_MHz','power_clock_call_ns'],
            inputs={k:m for k,(_,m) in host.items()},images={k:m for k,(_,m) in bins.items()},
            full_miner=False,continuous_30min=False)
        self.check()
        device_free()
        self.meta['idle']=d.wait_idle(self.meter,args.wait)
    def check(self):
        check(self.s.at()<1200*10**9,'time limit')
        issue.guard()
        return self.s.safe()
    def save(self,k,v):
        r.write_new(self.stem/(k+'.json.gz'),v)
        print('SAVED',k,len(v.get('rows',[])),round(self.s.at()/1e9,2),flush=True)
    def connect(self):
        self.dev=d.Device(self.stack)
        check(self.dev.nsm==170,'SM count')
        self.fn={t:load(self.dev,self.stack,c,m) for t,(c,m) in self.bins.items()}
        self.im=self.meta['images']
        for t,m in self.im.items():
            expected=3 if t in FP or t in ('dual','extended','trace32','trace128') else 1
            if t!='interval':check(m['resident_ctas']==expected,('residency',t,m['resident_ctas']))
        z=d.i32()
        self.dev.call('cuOccupancyMaxActiveBlocksPerMultiprocessor',C.byref(z),self.fn['strips'],256,C.c_size_t(0))
        check(z.value>=2,'need at least two DP blocks')
        self.im['strips']['wide_ctas']=z.value
        print('strips resident with 0 B dynamic',z.value,flush=True)
        self.save('manifest',self.meta)
    def verify(self,c):
        got=c.verify()
        check(got==[h for _,h in c.m['outputs']],'output '+c.key)
        return got
    def case(self,es,key):
        c=Case(self.dev,es,self.host[key])
        c.key=key
        return c
    def row(self,c,tag,depth=1,loops=1,warm=0):
        t='strips' if tag in ('wide','narrow') else tag
        f=self.fn[t];m=self.im[t] if tag!='wide' else dict(self.im[t],smem=0)
        if warm:
            c.clear()
            c.batch(f,m,warm)
        c.clear()
        self.dev.call('cuCtxSynchronize')
        pre=self.s.read()
        start=self.s.at()
        events=[c.batch(f,m,depth) for _ in range(loops)]
        self.dev.call('cuCtxSynchronize')
        end=self.s.at()
        post=self.s.read()
        return dict(key=c.key,tag=tag,cubin=m['cubin_sha256'],smem=m['smem'],depth=depth,events=events,
            start=start,end=end,pre=pre,post=post,safe=self.s.safe(),got=self.verify(c))
    def power(self,loaded=False):
        self.check();device_free()
        with ExitStack() as es:
            if loaded:
                c=self.case(es,'load')
                run=lambda:c.batch(self.fn['phase3'],self.im['phase3'],16)
                c.clear()
                for _ in range(28):run()
            else:check(not hasattr(self,'dev'),'no context yet')
            cmd=[str(d.SYS/'nvidia-smi.exe'),'dmon','-s','puc','-d','1','-c','32']
            raw=[];safe=[];events=[];halt=threading.Event();errors=[]
            def sample():
                try:
                    while not halt.is_set():
                        t=time.monotonic()
                        x=self.s.read()
                        v=d.u32()
                        a=self.s.at()
                        check(self.meter.lib.nvmlDeviceGetPowerUsage(self.meter.handle,C.byref(v))==0,'power')
                        raw.append(x+[(self.s.at()+a)//2,v.value])
                        time.sleep(max(.001,t+.02-time.monotonic()))
                except Exception as ex:errors.append(ex)
            start=self.s.at()
            with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=0x08000000) as proc:
                th=threading.Thread(target=sample,daemon=True);th.start()
                try:
                    next_check=start
                    while self.s.at()-start<32500000000:
                        if self.s.at()>next_check:
                            safe.append(self.check());next_check=self.s.at()+500000000
                        if loaded:events.append(run())
                        else:time.sleep(.05)
                    end=self.s.at()
                finally:halt.set();th.join(3)
                output,err=proc.communicate(timeout=8)
                check(proc.returncode==0 and not err.strip(),'dmon')
            check(not errors and len(raw)>200 and not th.is_alive(),'power trace')
            dmon=output.decode('ascii').splitlines()
            rows=[line for line in dmon if line.strip() and not line.lstrip().startswith('#')]
            check(len(rows)==32,'dmon rows')
            self.save('loaded' if loaded else 'idle',dict(benchmark_context=loaded,load='phase3' if loaded else None,
                start=start,end=end,raw=raw,extra_columns=['power_usage_ns','power_usage_mW'],safe=safe,dmon=dmon,
                depth=16,events=events,got=self.verify(c) if loaded else []))
    def trajectory(self):
        rng=random.Random(340411)
        for part in range(3):
            rows=[]
            for j in range(4*part,4*part+4):
                self.check()
                with ExitStack() as es:
                    c=self.case(es,f'p{j}_1024')
                    prime=self.case(es,f'p{j}_1024')
                    prime.clear()
                    mem=d.memory(self.dev,es,1020*33*3*8)
                    original=c.argv
                    ptrs=(d.ptr*5)(*(C.addressof(x) for x in c.args),C.addressof(mem))
                    tasks=[(k,state) for k in ('dual','trace32','trace128') for state in ('rest','train')]
                    rng.shuffle(tasks)
                    for tag,state in tasks:
                        stride={'trace32':32,'trace128':128}.get(tag)
                        c.argv=ptrs if stride else original
                        c.clear()
                        if stride:
                            sz=1020*(1024//stride+1)*3*8
                            self.dev.call('cuMemsetD8Async',mem,255,C.c_size_t(sz),self.dev.stream)
                        self.dev.call('cuCtxSynchronize')
                        pre=self.s.read()
                        if state=='rest':time.sleep(.05)
                        else:prime.batch(self.fn['dual'],self.im['dual'],8)
                        a=self.s.at()
                        ns=c.batch(self.fn[tag],self.im[tag],1)
                        self.dev.call('cuCtxSynchronize')
                        b=self.s.at()
                        post=self.s.read()
                        data=dict(key=c.key,tag=tag,state=state,cubin=self.im[tag]['cubin_sha256'],start=a,end=b,
                                  pre=pre,post=post,depth=1,events=[ns],safe=self.s.safe(),got=self.verify(c))
                        if stride:
                            x=np.empty((1020,1024//stride+1,3),'<u8')
                            self.dev.call('cuMemcpyDtoH_v2',d.ptr(x.ctypes.data),mem,C.c_size_t(sz))
                            check((x[:,:,0]<65535).all() and (x[:,1:,1]>x[:,:-1,1]).all(),'stamps')
                            x[:,:,1]-=x[:,:,1].min()
                            x[:,:,2]-=x[:,:1,2].copy()
                            check(x.max()<2**32,'timestamp bounds')
                            # Channel, chunk, block. Keep SM, relative ns and relative clock64.
                            data['stride']=stride
                            data['marks']=base64.b64encode(x.transpose(2,1,0).astype('<u4').tobytes(order='C')).decode()
                        rows.append(data)
            self.save('trajectory'+str(part),dict(rows=rows))
    def sweep(self):
        rng=random.Random(340519)
        rows=[]
        for j in range(12):
            self.check()
            with ExitStack() as es:
                c=self.case(es,f'p{j}_1024')
                prime=self.case(es,f'p{j}_1024')
                prime.clear()
                for n in palindrome(SCAN,rng):
                    c.key=f'p{j}_{n}';c.m=self.host[c.key][1];c.args[-1].value=n
                    c.bufs=[(q,size,c.m['outputs'][0][1]) for q,size,h in c.bufs]
                    c.clear()
                    prime.batch(self.fn['dual'],self.im['dual'],5)
                    # Equal brief rest from the same load. Time only the measured launch.
                    time.sleep(.01)
                    rows.append(self.row(c,'extended'))
            print('scan',j+1,flush=True)
        self.save('scan',dict(rows=rows))
    def gaps(self,armed):
        rows=[];rng=random.Random(345844)
        with ExitStack() as es,optional_lock(armed) as locked:
            call=self.dev.call
            events=[d.ptr() for _ in range(17)]
            for e in events:
                call('cuEventCreate',C.byref(e),0);es.callback(call,'cuEventDestroy_v2',e)
            buf=d.memory(self.dev,es,256*170*4)
            ns=d.u32();active=d.u32()
            argv=(d.ptr*3)(C.addressof(buf),C.addressof(ns),C.addressof(active))
            stream=self.dev.stream
            if locked:time.sleep(.4)
            for j in range(8):
                self.check()
                with ExitStack() as local:
                    c=self.case(local,f'p{j}_512')
                    prime=self.case(local,f'p{j}_512')
                    prime.clear()
                    for mode,gap in palindrome([(x,g) for x in MODES for g in GAPS],rng):
                        if locked:check(not (SIG/'done').exists(),'lost clock control')
                        c.clear()
                        ns.value=gap*1000
                        active.value=int(mode=='int32')
                        pre=self.s.read()
                        prime.batch(self.fn['dual'],self.im['dual'],12)
                        a=self.s.at()
                        call('cuEventRecord',events[0],stream)
                        for i in range(8):
                            if gap:
                                if mode=='host':
                                    call('cuEventSynchronize',events[i*2])
                                    until=clock()+gap*1000
                                    if gap>=500:time.sleep((gap-120)/1e6)
                                    while clock()<until:pass
                                else:
                                    g,t=(170,256) if mode=='int32' else (1,32)
                                    call('cuLaunchKernel',self.fn['interval'],g,1,1,t,1,1,0,stream,argv,None)
                            call('cuEventRecord',events[2*i+1],stream)
                            call('cuLaunchKernel',self.fn['dual'],1020,1,1,128,1,1,0,stream,c.argv,None)
                            call('cuEventRecord',events[2*i+2],stream)
                        call('cuCtxSynchronize')
                        b=self.s.at()
                        post=self.s.read()
                        def read(x,y):
                            ms=C.c_float();call('cuEventElapsedTime',C.byref(ms),x,y)
                            return round(ms.value*1e6)
                        spans=[read(x,y) for x,y in zip(events,events[1:])]
                        rows.append(dict(key=c.key,tag='dual',mode=mode,gap_us=gap,start=a,end=b,depth=1,
                            cubin=self.im['dual']['cubin_sha256'],pre=pre,post=post,events=spans[1::2],
                            delays=spans[::2],event_total=read(events[0],events[-1]),got=self.verify(c),safe=self.s.safe()))
                print('recovery',j+1,'of 8',self.s.safe()[1]['clock'],flush=True)
        self.save('gaps',dict(rows=rows,request_MHz=2700 if locked else None))
    def formats(self):
        rng=random.Random(349941);rows=[];pilot=[]
        for j in range(12):
            for n in rng.sample([16384,32768],2):
                self.check()
                with ExitStack() as es:
                    cases={t:self.case(es,f'e{j}_{n}_{t}') for t in FP}
                    for t,c in cases.items():pilot.append(self.row(c,t))
                    for t in palindrome(FP,rng):
                        rows.append(self.row(cases[t],t,depth=8 if n==16384 else 4))
            print('formats',j+1,flush=True)
        self.save('formats',dict(rows=rows,pilot=pilot))
        rows=[]
        for t in palindrome(FP,rng):
            self.check()
            with ExitStack() as es:
                c=self.case(es,f'e12_16384_{t}')
                c.clear()
                c.batch(self.fn[t],self.im[t],12)
                c.clear()
                pre=self.s.read()
                safe=[];events=[]
                start=self.s.at()
                while self.s.at()-start<10100000000:
                    events.append(c.batch(self.fn[t],self.im[t],12))
                    safe.append(self.s.safe())
                    if len(events)%10==0:issue.guard()
                self.dev.call('cuCtxSynchronize')
                end=self.s.at()
                rows.append(dict(key=c.key,tag=t,cubin=self.im[t]['cubin_sha256'],smem=0,depth=12,events=events,
                            start=start,end=end,pre=pre,post=self.s.read(),samples=safe,safe=self.s.safe(),got=self.verify(c)))
                print('steady',len(rows),t,round(c.m['ops']*12*len(events)/(end-start)/1000,2),flush=True)
        self.save('steady',dict(rows=rows))
    def integers(self):
        rng=random.Random(341433);rows=[]
        for j in range(8):
            self.check()
            with ExitStack() as es:
                a=self.case(es,f'i{j}_1');b=self.case(es,f'i{j}_16')
                for tag in palindrome(ARMS,rng):
                    if tag in MM:rows.append(self.row(a,tag,16))
                    else:rows.append(self.row(b,tag))
            print('integer',j+1,flush=True)
        self.save('integer',dict(rows=rows))
    def run(self,armed):
        self.power()
        self.connect()
        self.trajectory()
        self.gaps(armed)
        self.sweep()
        self.formats()
        self.integers()
        self.power(True)
        device_free()
        print('ALL SAVED',round(self.s.at()/1e9,3),flush=True)

def main():
    armed='--use-signal' in sys.argv
    if armed:sys.argv.remove('--use-signal')
    args=r.parse(__doc__)
    bins=build(args)
    if not args.device:return
    host=hosts()
    print('READY FOR IDLE',len(host),flush=True)
    wait_ready()
    with ExitStack() as es:Bench(args,es,bins,host).run(armed)

if __name__=='__main__':main()
