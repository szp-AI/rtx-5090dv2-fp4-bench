"""R33 GPU-only matrix tests. No pool, clock, power-setting or miner control."""
from k780_build33 import (compile33, SEED, SWEEP, SHARES, WAVES, host_key, all_hosts, restore,
                          check, issue, d, r, C, np, Path, random, cpu)
from k780_run32 import clock, energy, load, Case, device_free, ExitStack, time, sys
import threading

class Field(C.Structure):
    _fields_=[('field',d.u32),('scope',d.u32),('timestamp',d.u64),('latency',d.u64),
              ('vtype',d.u32),('rc',d.u32),('value',d.u64)]

class Sensors:
    def __init__(self,meter):
        self.m=meter
        self.zero,self.ezero,_=energy(meter)
    def at(self):return clock()-self.zero
    def read(self):
        t,e,err=energy(self.m)
        f=Field(186)
        u=self.at()
        rc=self.m.lib.nvmlDeviceGetFieldValues(self.m.handle,1,C.byref(f))
        v=self.at()
        check(rc==0 and f.rc==0 and f.vtype==1 and f.value<1000000,'NVML instant')
        c=d.u32()
        check(self.m.lib.nvmlDeviceGetClockInfo(self.m.handle,1,C.byref(c))==0,'SM clock')
        z=self.at()
        return [t-self.zero,e-self.ezero,err,(u+v)//2,f.value,(v+z)//2,c.value,z-u]
    def safe(self):
        s=self.m.sample()
        return [self.at(),s]
    def trace(self,ms):return Trace(self,ms)

class Trace:
    def __init__(self,s,ms):
        self.s=s;self.dt=ms/1000;self.stop=threading.Event()
        self.log=[];self.error=None
    def loop(self):
        try:
            while not self.stop.is_set():
                t=time.monotonic()
                self.log.append(self.s.read())
                time.sleep(max(0.,t+self.dt-time.monotonic()))
        except Exception as ex:self.error=ex
    def __enter__(self):
        self.th=threading.Thread(target=self.loop,daemon=True)
        self.th.start()
        return self.log
    def __exit__(self,*unused):
        self.stop.set()
        self.th.join(timeout=3)
        check(not self.th.is_alive(),'sampling exit')
        if self.error:raise self.error

def schedule():
    # Four independently seeded A/A pairs per A/B seed. Reverse the reporting label in half.
    rng=random.Random(339958)
    pool=list(range(64))
    rng.shuffle(pool)
    signs=[0,1]*32; rng.shuffle(signs)
    ab=[0,1]*8;rng.shuffle(ab)
    for j in range(16):
        block=[('AA',i,signs[i]) for i in pool[4*j:4*j+4]]+[('AB',j,ab[j])]
        rng.shuffle(block)
        for k,i,flip in block:
            tags=['phase3']*2 if k=='AA' else ['head12','phase3']
            if flip:tags=tags[::-1]
            if k=='AB':tags=tags+tags[::-1]
            yield (k,i,flip,tags)

def order_b():
    rng=random.Random(333372)
    for j in range(4):
        order=list(WAVES)
        rng.shuffle(order)
        for w in order:
            a=list(SWEEP)
            rng.shuffle(a)
            yield j,w,a+a[::-1]

def order_c(j):
    choices=[(n,w,t) for n in (1,10,100) for w in ('rest','warm') for t in range(4)]
    rng=random.Random(338001+j)
    rng.shuffle(choices)
    for n,w,t in choices:
        both=['dual','shadow'] if (t+j)%2==0 else ['shadow','dual']
        for k in both:yield n,w,t,k
    yield 10000,'rest',0,'dual'

class Runner:
    def __init__(self,args,stack,bins,hosts):
        dev,meter,base=issue.enter(stack,args)
        device_free()
        self.s=Sensors(meter)
        self.dev=dev
        self.path=args.device
        self.fn={t:load(dev,stack,b,m) for t,(b,m) in bins.items()}
        self.images={t:m for t,(_,m) in bins.items()}
        self.hosts=hosts
        self.doc=dict(schema=33,sm=170,limit=400,**base,images=self.images,
            inputs={k:v[1] for k,v in hosts.items()},rows=[],controls=[],
            telemetry=['energy_ns','energy_mJ','energy_query_ns','instant_ns','instant_mW','clock_ns','SM_MHz','power_clock_call_ns'],
            continuous=False,full_miner=False)
        self.seen=set()
    def save(self,stage=''):
        path=Path(str(self.path)+'.'+stage) if stage else self.path
        self.doc['latest']=self.s.safe()
        r.write_new(path,self.doc)
        print('saved',stage or 'complete',len(self.doc['rows']),flush=True)
    def check(self):
        check(self.s.at()<640*10**9,'session limit')
        issue.guard();self.s.safe()
    def case(self,es,key):
        self.check()
        c=Case(self.dev,es,self.hosts[key])
        c.key=key
        if c.m['kind']=='fp':
            c.shadow=d.memory(self.dev,es,1020*5*8)
            c.ptrs=(d.ptr*5)(*(C.addressof(x) for x in c.args),C.addressof(c.shadow))
            c.orig=c.argv
        return c
    def choose(self,c,tag):
        if c.m['kind']=='fp':c.argv=c.ptrs if tag=='shadow' else c.orig
        return self.fn[tag],self.images[tag]
    def verify(self,c):
        got=c.verify()
        check(got==[h for n,h in c.m['outputs']],'numeric result '+c.key)
        return got
    def pilot(self,c,tag):
        ident=(tag,tuple(c.m['grid']),c.m.get('rounds',0))
        if ident in self.seen:return
        fn,m=self.choose(c,tag)
        c.clear()
        ns=c.batch(fn,m,1)
        got=self.verify(c)
        self.doc['controls'].append(dict(key=c.key,tag=tag,event_ns=ns,got=got))
        self.seen.add(ident)
    def calibrate(self):
        with ExitStack() as es:
            c=self.case(es,host_key('AA',0))
            self.pilot(c,'phase3')
            fn,m=self.choose(c,'phase3')
            c.clear()
            cycles=[]
            safe=[]
            with self.s.trace(5) as raw:
                for i in range(2):
                    self.check()
                    time.sleep(2.7)
                    safe.append(self.s.safe())
                    self.dev.call('cuCtxSynchronize')
                    start=self.s.at()
                    batches=[]
                    while self.s.at()-start<6*10**9:
                        batches.append(c.batch(fn,m,16))
                        safe.append(self.s.safe())
                    self.dev.call('cuCtxSynchronize')
                    end=self.s.at()
                    cycles.append(dict(start=start,end=end,events=batches,depth=16))
                time.sleep(2.7)
            self.doc['step']=dict(cycles=cycles,raw=raw,safety=safe,tag='phase3',key=c.key,got=self.verify(c))
            print('steps',len(raw),[round((v['end']-v['start'])/1e9,3) for v in cycles],flush=True)
    def mixed(self,c,tag,kind,j,slot,flip,w=1):
        self.check()
        fn,m=self.choose(c,tag)
        c.clear()
        c.batch(fn,m,4 if kind!='B' else 1)
        c.clear()
        depth=32 if kind!='B' else max(1,8//w)
        repeat=4 if kind!='B' else 32//w//depth
        self.dev.call('cuCtxSynchronize')
        before=self.s.read()
        t0=self.s.at()
        events=[];raw=[]
        for z in range(repeat):
            events.append(c.batch(fn,m,depth))
            raw.append(self.s.read())
        self.dev.call('cuCtxSynchronize')
        t1=self.s.at()
        after=self.s.read()
        self.doc['rows'].append(dict(kind=kind,key=c.key,tag=tag,j=j,slot=slot,flip=flip,waves=w,
            cubin=m['cubin_sha256'],start=t0,end=t1,depth=depth,events=events,
            before=before,after=after,raw=raw,safety=self.s.safe(),checked=self.verify(c)))
    def test_a(self):
        for index,(k,j,flip,tags) in enumerate(schedule()):
            with ExitStack() as es:
                c=self.case(es,host_key(k,j))
                for tag in dict.fromkeys(tags):self.pilot(c,tag)
                for slot,tag in enumerate(tags):self.mixed(c,tag,k,j,slot,flip)
            if index%10==9:print('A',index+1,'of 80',round(self.s.at()/1e9,1),flush=True)
    def test_b(self):
        for j,w,tags in order_b():
            with ExitStack() as es:
                c=self.case(es,host_key('B',j,w))
                for tag in dict.fromkeys(tags):self.pilot(c,tag)
                for slot,tag in enumerate(tags):self.mixed(c,tag,'B',j,slot,slot//6,w)
            print('B',j,w,round(self.s.at()/1e9,1),flush=True)
    def fp(self,c,tag,j,n,state,rep):
        self.check()
        fn,m=self.choose(c,tag)
        self.pilot(c,tag)
        c.clear()
        if tag=='shadow':
            self.dev.call('cuMemsetD8Async',c.shadow,255,C.c_size_t(1020*5*8),self.dev.stream)
        self.dev.call('cuCtxSynchronize')
        if state=='warm':c.batch(self.fn['dual'],self.images['dual'],48)
        else:time.sleep(.325)
        self.dev.call('cuCtxSynchronize')
        depth={1:1,10:5,100:49,10000:48}[n]
        events=[];safe=[]
        before=self.s.read()
        t0=self.s.at()
        self.dev.call('cuCtxSynchronize')
        while True:
            events.append(c.batch(fn,m,depth))
            if n<10000:break
            safe.append(self.s.safe())
            if self.s.at()-t0>=10000000000:break
        self.dev.call('cuCtxSynchronize')
        t1=self.s.at()
        after=self.s.read()
        row=dict(kind='C',key=c.key,tag=tag,j=j,target_ms=n,state=state,rep=rep,
            cubin=m['cubin_sha256'],start=t0,end=t1,depth=depth,events=events,
            before=before,after=after,raw=[],internal_checks=safe,safety=self.s.safe(),checked=self.verify(c))
        if tag=='shadow':
            stamps=np.empty((1020,5),'<u8')
            self.dev.call('cuMemcpyDtoH_v2',d.ptr(stamps.ctypes.data),c.shadow,C.c_size_t(stamps.nbytes))
            check(np.all(stamps[:,3]>stamps[:,2]) and np.all(stamps[:,:2]<65535),'shadow missing')
            stamps[:,2:4]-=stamps[:,2].min()
            row['last_launch']=stamps.tolist()
        self.doc['rows'].append(row)
    def test_c(self):
        self.doc['fp_samples']=[]
        for j in range(4):
            with ExitStack() as es:
                half=self.case(es,host_key('C',j,1,512))
                full=self.case(es,host_key('C',j))
                for c in (half,full):
                    for tag in ('dual','shadow'):self.pilot(c,tag)
                with self.s.trace(5) as samples:
                    for n,state,t,tag in order_c(j):
                        self.fp(half if n==1 else full,tag,j,n,state,t)
                # Only the samples surrounding each workload are needed.
                keep=[s for s in samples if any(x['start']-10**7<=s[0]<=x['end']+10**7
                      for x in self.doc['rows'][-49:])]
                self.doc['fp_samples'].append(keep)
            print('C',j,len(keep),round(self.s.at()/1e9,1),flush=True)
    def run(self):
        for key,part in [('step',self.calibrate),('A',self.test_a),('B',self.test_b),('C',self.test_c)]:
            device_free()
            part()
            self.save(key if key!='C' else '')

def main():
    standby='--standby' in sys.argv
    if standby:sys.argv.remove('--standby')
    cache=None
    if '--cache' in sys.argv:
        i=sys.argv.index('--cache')
        cache=Path(sys.argv[i+1]),sys.argv[i+2]
        del sys.argv[i:i+3]
    args=r.parse(__doc__)
    bins=compile33(args)
    hosts=restore(*cache) if cache else all_hosts()
    print('CPU and images ready',len(hosts),flush=True)
    if not args.device:return
    for tail in ('step','A','B'):check(not Path(str(args.device)+'.'+tail).exists(),'new prefix required')
    if standby:
        until=clock()+240*10**9
        while True:
            try:issue.guard();break
            except ValueError as ex:
                if str(ex)!='competing load' or clock()>=until:raise
                time.sleep(.5)
    with ExitStack() as stack:Runner(args,stack,bins,hosts).run()

if __name__=='__main__':main()
