"""R41 two-arm experiment only. Generated from R37 with fixed-minimum pools."""
from build_or4 import or_work,or4_compile,pair_plan,PAIR,TAG
from observed_run import Watch,utc,sha
from k780_build36 import (r,d,C,np,compile36,prepare,check,issue,digest,policy,wire,q,Q,
                           N,Path,IM,SUB,os,random)
from k780_run32 import Case,load,energy,PAD,device_free
from k780_run34 import wait_ready
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
import time

clock=time.perf_counter_ns
SEC=10**9
SECONDS=21
WORDS=4177920
STRIDE=4*WORDS+2*PAD
BATCH=4
SLOTS=1104                    # WDDM headroom. Fix R37 to its documented 80 + 1024 minimum.
WARM_SLOTS=80
MIN_TIMED_SLOTS=1024
RESERVE=4*2**30
CASE_BUDGET=64*2**20          # Inputs, Case's own output and allocation rounding.

class CaptureIncomplete(RuntimeError):
    def __init__(self,reason,**context):
        super().__init__(reason)
        self.details=dict(reason=reason,**context)

def split_capacity(free):
    # Both pools coexist through the last launch. No transfer or reuse in the window.
    available=(free-RESERVE-CASE_BUDGET)//STRIDE
    timed=min(SLOTS,available//BATCH*BATCH)-WARM_SLOTS
    if timed<MIN_TIMED_SLOTS:
        raise CaptureIncomplete('insufficient_free_memory',free_bytes=free,
            required_bytes=RESERVE+CASE_BUDGET+(WARM_SLOTS+MIN_TIMED_SLOTS)*STRIDE)
    return WARM_SLOTS,timed

def check_batch(phase,offset,capacity):
    check(offset>=0 and offset%BATCH==0 and capacity%BATCH==0,'batch alignment')
    if offset+BATCH>capacity:
        raise CaptureIncomplete('distinct_output_capacity_exhausted',phase=phase,
                                used=offset,capacity=capacity,requested=offset+BATCH)

def hold(root,ex,window):
    record=dict(status='capture_incomplete',decision='RETEST_HELDOUT',assessed='RETEST_HELDOUT',
                all_done=False,performance_pass=None,q5_TOPS=None,window=window,**ex.details)
    save(root,'end',record)
    print('capture_incomplete / RETEST_HELDOUT',record,flush=True)
    return record

def free_bytes(dev):
    avail,total=C.c_size_t(),C.c_size_t()
    dev.call('cuMemGetInfo_v2',C.byref(avail),C.byref(total))
    return avail.value

def reserve(dev,es,slots):
    try:
        return d.memory(dev,es,slots*STRIDE)
    except RuntimeError as ex:
        if not str(ex).startswith('cuMemAlloc_v2 failed (2)'):raise
        raise CaptureIncomplete('device_allocation_failed',slots=slots) from ex

def save(root,name,data):
    r.write_new(root/(name+'.json.gz'),data)

def safety(meter):
    def get(name,*args,fmt=d.u32):
        x=fmt()
        rc=getattr(meter.lib,'nvmlDeviceGet'+name)(meter.handle,*args,C.byref(x))
        check(rc==0,(name,rc))
        return x.value
    s=dict(clock=get('ClockInfo',1),C=get('Temperature',0),limit=get('PowerManagementLimit')/1000,
           reasons=get('CurrentClocksThrottleReasons',fmt=d.u64))
    check(s['limit']==400 and s['C']<70 and not (s['reasons']&(8|32|64|128)),'safety stop')
    return s

def power(meter,zero):
    # Two cumulative-energy calls in the whole window. No other energy reads.
    points=[]
    a,lo,left=energy(meter)
    for k in range(SECONDS+1):
        due=a+k*SEC
        time.sleep(max(0,(due-clock())/SEC))
        t=clock()
        s=meter.sample()
        u=clock()
        points.append(dict(k=k,at_ns=(t+u)//2-zero,cost_ns=u-t,**s))
        if k<SECONDS:issue.guard()
    b,hi,right=energy(meter)
    check(hi>lo and b-a>=20*SEC,'energy endpoints')
    return dict(a=a-zero,b=b-zero,mJ=[lo,hi],call_ns=[left,right],samples=points,
                calls=2,hz=1,source='NVML GetPowerUsage and endpoint GetTotalEnergyConsumption')

def checked(c,gold):
    ((buf,n,expected),)=c.bufs
    record=c.m['wire36']
    check(n==4*WORDS==gold.nbytes and expected==record['output'],'truth geometry/hash')
    a=np.empty(n+2*PAD,'u1')
    c.dev.call('cuMemcpyDtoH_v2',d.ptr(a.ctypes.data),buf,C.c_size_t(a.size))
    guard=bool((a[:PAD]==0x96).all() and (a[-PAD:]==0x96).all())
    actual=a[PAD:-PAD].view('<u4')
    errors=int(np.count_nonzero(actual!=gold.view('<u4').ravel()))
    h=q.sha(actual)
    return dict(words=WORDS,errors=errors,expected=expected,got=[h],canaries=guard,
                ok=bool(guard and h==expected and not errors))

class Trial:
    def __init__(self,args,es,bins,spec):
        self.root=args.device
        self.root.mkdir()
        self.spec=spec
        self.zero=clock()
        self.m=d.Meter(es)
        info=d.gpu()
        check(info['gpu']=='NVIDIA GeForce RTX 5090 D v2' and info['driver']=='595.79','hardware')
        device_free()
        # One sample per second, even when acquiring the GPU.
        idle=0
        for _ in range(args.wait):
            time.sleep(1)
            issue.guard()
            s=self.m.sample()
            idle=idle+1 if s['util']<25 and s['W']<170 else 0
            if idle>=5:break
        check(idle>=5,'busy')
        print('IDLE',s,flush=True)
        v=self.dev=d.Device(es)
        check(v.nsm==170 and v.attr(10)==32 and v.attr(39)==1536,'SM attributes')
        self.fn={t:load(v,es,cub,m) for t,(cub,m) in bins.items()}
        self.im={t:m for t,(_,m) in bins.items()}
        for t,m in self.im.items():
            check(m['resident_ctas']==(4 if t==TAG else 3) and m['nt']==128 and m['smem']==0,'resource mismatch')
            m['max_resident_warps']=m['resident_ctas']*m['nt']//v.attr(10)
            m['theoretical_occupancy']=m['resident_ctas']*m['nt']/v.attr(39)
        self.results=dict(group='Or4_vs_q0',source='local_matched_screen',schema='Or4-v1',device=dict(
            gpu=info['gpu'],driver=info['driver'],sm=170,limit=400,max_warps=v.attr(39)//v.attr(10),
            clock_setting='unchanged',achieved_warp_occupancy=None),images=self.im,idle=s,
            queue=SUB['subset']['queue36.json'],contracts=SUB['subset']['contract36.json'],
            pins=SUB['subset']['s3pins.json'],plan=spec,checks=[],rows=[],completed=False,
            full_miner=False,acceptance=dict(FP4=None,PRL=None),continuous=False,
            q5_speed_veto=False,energy_evidence_valid=False,power_budget_pass=None)
        save(self.root,'manifest',self.results)
    def now(self):return clock()-self.zero
    def guard(self):
        check(self.now()<360*SEC,'trial budget')
        issue.guard()
        return safety(self.m)
    def one(self,t,c,gold,phase,j=None,side=None):
        m=c.m
        n=m['rounds']
        w=m['wire36']
        check(n==(1 if phase=='layout' else N) and m['grid']==[510,1],'work')
        wire.verify_record(w,m['inputs'],m['outputs'][0][1],n)
        pre=self.guard()
        c.clear()
        self.dev.call('cuCtxSynchronize')
        a=self.now()
        event=c.batch(self.fn[t],self.im[t],1)
        self.dev.call('cuCtxSynchronize')
        b=self.now()
        post=self.guard()
        item=dict(j=j,side=side,tag=t,phase=phase,n=n,launches=1,work=or_work(t,n),
                  cubin=self.im[t]['cubin_sha256'],binding_sha256=w['binding_sha256'],
                  inputs=m['inputs'],telemetry_before=pre,telemetry_after=post,**checked(c,gold))
        if not item['ok']:
            save(self.root,'failed',item)
            raise RuntimeError('output mismatch')
        if side is not None:
            check(min(event,b-a)>=policy.MIN_NS,'short window')
            item.update(begin_ns=a,end_ns=b,wall_ns=b-a,event_ns=event)
            self.results['rows'].append(item)
        else:self.results['checks'].append(item)
    def check_all(self,layout,cases):
        for j,(host,gold) in enumerate([layout]+cases):
            with ExitStack() as es:
                c=Case(self.dev,es,host)
                for t in PAIR if j==0 else self.spec['orders'][(j-1)%12][0]:
                    self.one(t,c,gold,'layout' if j==0 else 'full' if j<=12 else 'steady_input',
                             j-1 if j else None)
        check(len(self.results['checks'])==30,'preflight')
        print('ALL layout / matched / steady input readbacks OK',flush=True)
    def matched(self,cases):
        device_free()
        self.results['layout_pass']=True
        check(policy.next_stage(covered=False,lease=True,layout=True,long_checks=True)=='joint','schedule')
        for j,(ab,ba) in enumerate(self.spec['orders']):
            host,gold=cases[j]
            with ExitStack() as es:
                c=Case(self.dev,es,host)
                for side,seq in enumerate([ab,ba]):
                    for t in seq:self.one(t,c,gold,'joint',j,side)
        z=self.results
        check(len(z['rows'])==48,'complete pairs')
        z.update(completed=True,enabled=True)
        save(self.root,'q',z)
        for arm in PAIR:
            obs=[x for x in z['rows'] if x['tag']==arm]
            print('MATCHED',arm,sum(x['work']['ops'] for x in obs)/sum(x['wall_ns'] for x in obs)/1000,flush=True)
    def block(self,c,t,pool,offset,capacity,phase):
        v=self.dev
        check_batch(phase,offset,capacity)
        a=self.now()
        v.call('cuEventRecord',v.start,v.stream)
        for p in range(offset,offset+BATCH):
            # Kernel parameters are copied at launch. Never overwrite a scored output.
            c.args[-2].value=pool.value+p*STRIDE+PAD
            v.call('cuLaunchKernel',self.fn[t],510,1,1,128,1,1,0,v.stream,c.argv,None)
        v.call('cuEventRecord',v.end,v.stream)
        v.call('cuEventSynchronize',v.end)
        b=self.now()
        ms=C.c_float()
        v.call('cuEventElapsedTime',C.byref(ms),v.start,v.end)
        check(0<ms.value<1200,'batch duration')
        return [a,b,round(ms.value*1e6)]
    def verify_pool(self,pools,gold):
        # Bit-for-bit validation of every distinct output after the continuous interval.
        target=gold.view('<u4').ravel()
        a=np.empty(STRIDE,'u1')
        out=a[PAD:-PAD].view('<u4')
        counts=[]
        for pool,used in pools:
            for k in range(used):
                if k%64==0:self.guard()
                start=d.u64(pool.value+k*STRIDE)
                self.dev.call('cuMemcpyDtoH_v2',d.ptr(a.ctypes.data),start,C.c_size_t(STRIDE))
                check((a[:PAD]==0x96).all() and (a[-PAD:]==0x96).all(),'continuous canaries')
                counts.append(int(np.count_nonzero(out!=target)))
                check(not counts[-1],('continuous mismatch',len(counts)-1,counts[-1]))
        n=len(counts)
        return dict(errors=counts,canary_pairs=n,words=n*WORDS,expected=q.sha(target),ok=True)
    def steady(self,cases):
        self.window=None
        try:
            self.capture(cases)
        except CaptureIncomplete as ex:
            hold(self.root,ex,self.window)
            raise
    def capture(self,cases):
        with ExitStack() as es,ThreadPoolExecutor(1) as reader:
            v=self.dev
            initial=free_bytes(v)
            nw,nt=split_capacity(initial)
            warm_pool=reserve(v,es,nw)
            timed_pool=reserve(v,es,nt)
            print('Independent slots',nw,nt,'of',SLOTS,flush=True)
            for side,seq in enumerate(self.spec['steady']):
                j=12+side
                host,gold=cases[j]
                for t in seq:
                    self.window=dict(side=side,tag=t)
                    self.guard()
                    device_free()
                    print('STEADY',side,t,flush=True)
                    with ExitStack() as inner:
                        c=Case(v,inner,host)
                        remaining=free_bytes(v)
                        if remaining<RESERVE:
                            raise CaptureIncomplete('device_headroom',free_bytes=remaining)
                        for pool,slots in ((warm_pool,nw),(timed_pool,nt)):
                            v.call('cuMemsetD8Async',pool,0x96,C.c_size_t(slots*STRIDE),v.stream)
                        v.call('cuCtxSynchronize')
                        blocks=[]
                        while not blocks or blocks[-1][1]-blocks[0][0]<1.5*SEC:
                            blocks.append(self.block(c,t,warm_pool,len(blocks)*BATCH,nw,'warm'))
                            self.guard()
                        warm=len(blocks)
                        future=reader.submit(power,self.m,self.zero)
                        while not future.done():
                            blocks.append(self.block(c,t,timed_pool,(len(blocks)-warm)*BATCH,nt,'timed'))
                            check(self.now()-blocks[0][0]<27*SEC,'meter timeout')
                        watts=future.result()
                        self.guard()
                        check(len(blocks)>warm and blocks[-1][1]>=watts['b']-10**7,'meter coverage')
                        # Include the entire final batch. Power is independently time-aligned.
                        a,b=blocks[warm][0],blocks[-1][1]
                        elapsed=b-a
                        timed=BATCH*(len(blocks)-warm)
                        work=or_work(t,N)
                        tops=work['ops']*timed/elapsed/1000
                        print('READBACK',round(tops,3),'TOPS',timed,'timed launches',flush=True)
                        result=self.verify_pool(((warm_pool,warm*BATCH),(timed_pool,timed)),gold)
                        check(result['words']==len(blocks)*BATCH*WORDS,'incomplete verification')
                        doc=dict(j=j,side=side,tag=t,n=N,cubin=self.im[t]['cubin_sha256'],
                                 binding_sha256=c.m['wire36']['binding_sha256'],work=work,
                                 warm_batches=warm,batch=BATCH,wall_ns=elapsed,begin_ns=a,end_ns=b,
                                 blocks=blocks,launches=timed,event_ns=sum(z[2] for z in blocks[warm:]),
                                 slots=nw+nt,warm_slots=nw,timed_slots=nt,stride=STRIDE,
                                 initial_free_bytes=initial,remaining_bytes=remaining,
                                 status='complete',meter=watts,readback=result)
                        save(self.root,'long_%d_%s'%(side,t),doc)
                        print('VERIFIED',t,result['words'],flush=True)
        save(self.root,'end',dict(finish=self.now(),safety=self.guard(),all_done=True,status='complete'))

def main():
    args=r.parse(__doc__)
    bins=or4_compile(args)
    spec,layout,cases=pair_plan()
    if not args.device:return
    from k780_audit36 import read,D
    baseline=read(D/'raw'/'q.json.gz')
    check(not set(baseline['plan']['seeds']) & set(spec['seeds']),'no repeat')
    print('OR4 READY',utc(),flush=True)
    wait_ready()
    watchfile=args.device.with_suffix('.watch.json')
    check(not watchfile.exists(),'do not overwrite')
    watch=Watch(watchfile)
    watch.data['sources']={n:sha(Path(__file__).parent/n) for n in ['or4_run.py','build_or4.py','observed_run.py','Or4x1s0O1.cu','Or4x1s0O1.json']}
    class GuardedTrial(Trial):
        def guard(self):
            watch.check()
            return super().guard()
        def block(self,*p,**k):
            watch.check()
            return super().block(*p,**k)
    try:
        with watch.observe(),ExitStack() as es:
            trial=GuardedTrial(args,es,bins,spec)
            trial.check_all(layout,cases)
            trial.matched(cases)
            trial.steady(cases)
    finally:print('DEVICE RELEASED',utc(),flush=True)

if __name__=='__main__':main()
