"""Offline full K780 calculation and synthetic result verification.
This program never contacts a pool, loads an account or changes GPU settings.
Use --device NEW_FILE only for a bounded, exclusive benchmark on an idle card.
"""
import sys,os,time,json,gzip,ctypes as c,hashlib,random
from pathlib import Path
from contextlib import ExitStack
root=Path(__file__).resolve().parent
sys.path[:0]=[str(root),str(root.parent/'DV2-P0')]
from reference_full import (full,build_data,inputs,check,np,TAGS,SEEDS,MACS,
                              WORDS,TILES,CAP,sha,compare)
from guarded_confirm import Monitor
from paired_local import quiet,record,now
from full import load,d
N=4
PAD=4096
STEP=PAD+4+4*CAP+PAD
PERIOD=21*10**9
WARM=1500000000
CLOCK=time.perf_counter_ns
BASE='upstream'
def logical_output(tag,body):
    # The diagnostic kernel writes by physical threadIdx.x. The measured
    # kernel returns logical group IDs directly, with no host remapping.
    if full.SPECS[tag][3]<3:return body
    check(tag=='r32map','untested remap')
    physical=np.frombuffer(body,'<u4').reshape(-1,8,32,8)
    # The R32 permutation is its own inverse.
    return physical[:,[0,1,2,3,6,7,4,5]].tobytes()
def order(seed):
    p=TAGS[:];random.Random(seed).shuffle(p)
    return [p,p[::-1]]
def control(src):
    check(set(TAGS)==set(k for k,v in src['images'].items() if not k.endswith('_check')
                and v['loads']==v['stores']==v['stack']==0 and k not in src['aliases']),'eligible')
    check(all(src['images'][k]['sites']['IMMA']==480 for k in TAGS),'machine code')
    check(src['aliases'].get('u6v')==BASE and src['aliases'].get('u6v_check')==BASE+'_check','duplicates')
def slot_check(a,want,count,stopped=False):
    check(len(a)==count*STEP and count in (1,N),'payload size')
    checked=0
    for j in range(count):
        rec=a[j*STEP:(j+1)*STEP]
        check(rec[:PAD]==rec[-PAD:]==b'\x96'*PAD,'guards')
        n=int.from_bytes(rec[PAD:PAD+4],'little')
        check(0<=n<=CAP and n==(0 if stopped else len(want)),'selected count')
        off=PAD+4
        if not stopped:compare(np.frombuffer(rec[off:off+4*n],'<u4'),want)
        check(rec[off+4*n:-PAD]==b'\x96'*(4*(CAP-n)),'out of range')
        checked+=n
    return checked
def negative():
    witness=np.arange(512*8,dtype='<u4')
    pid=np.arange(512)
    lid=pid^((pid&128)>>1)
    physical=witness.reshape(-1,8)[lid].tobytes()
    check(physical!=witness.tobytes() and logical_output('r32map',physical)==witness.tobytes()
          and all(logical_output(t,physical)==physical for t in TAGS[:-1]),'warp permutation')
    want=np.array([7,21,12036,7280363],'<u4')
    b=bytearray(b'\x96'*STEP)
    b[PAD:PAD+4]=len(want).to_bytes(4,'little')
    b[PAD+4:PAD+20]=want[::-1].tobytes()
    check(slot_check(b,want,1)==4 and slot_check(b*4,want,4)==16,'host checks')
    for i in [0,PAD-1,PAD,PAD+4,PAD+14,PAD+20,-1,-PAD,-PAD-1]:
        x=b.copy();x[i]^=1
        try:slot_check(x,want,1)
        except ValueError:continue
        raise ValueError('fault accepted')
    print('9 receipt fault checks passed',flush=True)
class Benchmark:
    def __init__(self,es,watch,bins,doc):
        self.watch=watch
        self.doc=doc
        self.t0=CLOCK()
        self.v=d.Device(es)
        self.cu=self.v.call
        check(self.v.nsm==170 and self.v.attr(10)==32 and self.v.attr(39)==1536,'device')
        self.fn={}
        self.meta={}
        for t in TAGS:
            for key in [t,t+'_check']:
                cub,meta=bins[key]
                self.fn[key]=load(self.v,es,cub,meta)
                self.meta[key]=meta
                check(meta['resident_ctas']==1,'occupancy')
        self.dump=d.memory(self.v,es,32*WORDS+2*PAD)
        self.out=d.memory(self.v,es,STEP*N)
        self.ctrl=d.memory(self.v,es,4,np.zeros(1,'u4'))
        self.sync()
        free,total=c.c_size_t(),c.c_size_t()
        self.cu('cuMemGetInfo_v2',c.byref(free),c.byref(total))
        check(free.value>5*2**30,'minimum free memory')
    def now(self):return CLOCK()-self.t0
    def guard(self):
        check(self.now()<160*10**9,'budget')
        z=self.watch.guard()
        if z is None:z=self.watch.read()
        check(z['C']<63 and z['limit']==400 and not z['flags']&232,'health')
        return [z[k] for k in ['W','C','clock','util','flags','limit']]
    def sync(self):self.cu('cuStreamSynchronize',self.v.stream)
    def fill(self,dst,n,v):
        self.cu('cuMemsetD8Async',dst,v,d.u64(n),self.v.stream)
    def read(self,buf,n):
        v=c.create_string_buffer(n)
        self.cu('cuMemcpyDtoH_v2',v,buf,d.u64(n))
        return v.raw
    def bind(self,es,datum):
        host,self.digests,self.expected,m=datum
        self.m=m
        self.guard()
        def upload(x):
            p=d.memory(self.v,es,x.nbytes,x)
            check(self.read(p,x.nbytes)==x.tobytes(),'upload')
            return p.value
        pointers=list(map(upload,host))
        def param(count,ids,cap):
            return d.Params(*pointers[:4],m['m'],m['n'],m['k'],*pointers[4:],
                count,ids,cap,self.ctrl.value,m['lo'],m['hi'])
        self.args=[param(self.out.value+j*STEP+PAD,self.out.value+j*STEP+PAD+4,CAP) for j in range(N)]
        self.args+=[param(self.out.value+PAD,self.dump.value+PAD,WORDS*8)]
        self.av=[(d.ptr*1)(c.addressof(a)) for a in self.args]
        self.fill(self.ctrl,4,0)
        self.sync()
        es.callback(self.sync)
    def launch(self,key,j):
        m=self.meta[key]
        self.cu('cuLaunchKernel',self.fn[key],170,1,1,m['nt'],1,1,m['smem'],
                self.v.stream,self.av[j],None)
    def verify(self,tag):
        self.guard()
        n=WORDS*32
        self.fill(self.dump,n+2*PAD,0x96)
        self.launch(tag+'_check',N)
        self.sync()
        data=self.read(self.dump,n+2*PAD)
        check(data[:PAD]==data[-PAD:]==b'\x96'*PAD,'digest guards')
        raw=data[PAD:-PAD]
        body=logical_output(tag,raw)
        check((raw!=body)==(tag=='r32map'),'logical mapping')
        check(body==self.digests.tobytes() and sha(body)==self.m['digests'],'digest output '+tag)
        self.fill(self.ctrl,4,1)
        self.batch(tag,1,True)
        self.fill(self.ctrl,4,0)
        row=self.batch(tag,1,False)
        self.doc['checks'].append(dict(tag=tag,seed=self.m['seed'],digest=sha(body),physical=sha(raw),lanes=WORDS,
              guards=True,stopped=True,selected=self.m['selected'],count=row[4]))
    def batch(self,tag,n=N,stopped=False):
        pre=self.guard()
        t=self.now()
        self.fill(self.out,STEP*n,0x96)
        for j in range(n):self.fill(d.u64(self.out.value+STEP*j+PAD),4,0)
        self.cu('cuEventRecord',self.v.start,self.v.stream)
        for j in range(n):self.launch(tag,j)
        self.cu('cuEventRecord',self.v.end,self.v.stream)
        self.sync()
        dt=c.c_float()
        self.cu('cuEventElapsedTime',c.byref(dt),self.v.start,self.v.end)
        checked=slot_check(self.read(self.out,STEP*n),self.expected,n,stopped)
        end=self.now()
        check(0<dt.value<800 and 0<end-t<10**9,'duration')
        return [t,end,round(dt.value*1e6),pre,checked]
    def energy(self):
        v=d.u64()
        check(self.watch.lib.nvmlDeviceGetTotalEnergyConsumption(self.watch.handle,c.byref(v))==0,'NVML')
        return v.value
    def window(self,tag,phase,side,limit):
        self.guard();rows=[]
        if phase=='steady':initial=self.energy()
        begin=self.now()
        while True:
            rows.append(self.batch(tag))
            if rows[-1][1]-begin>=limit:break
        post=self.guard()
        self.sync()
        stop=self.now()
        consumed=self.energy()-initial if phase=='steady' else None
        data=dict(tag=tag,seed=self.m['seed'],phase=phase,side=side,batches=rows,post=post,
             start_ns=begin,stop_ns=stop,energy_mJ=consumed,launches=len(rows)*N)
        self.doc['windows'].append(data)
        speed=MACS*len(rows)*N/((stop-begin)*1000)
        if phase=='steady':print('STEADY',tag,side,len(rows)*N,round(speed,4),'TMAC/s',now(),flush=True)
        return stop-begin
    def run(self,all_data):
        clocks=dict.fromkeys(TAGS,0)
        for i in range(2):
            with ExitStack() as es:
                self.bind(es,all_data[i])
                for tag in TAGS:self.verify(tag)
                print('DIGEST + SELECTION PASS',i,len(TAGS)*WORDS,flush=True)
                for side,seq in enumerate(order(SEEDS[i])):
                    for t in seq:clocks[t]+=self.window(t,'screen',side,0)
        win=min(TAGS[1:],key=clocks.get)
        print('SCREEN',[(k,round(16*MACS/(1000*v),3)) for k,v in clocks.items()],'holdout',win,flush=True)
        self.doc['winner']=win
        for side,arm_order in enumerate([[BASE,win],[win,BASE]]):
            with ExitStack() as es:
                self.bind(es,all_data[2+side])
                for t in arm_order:self.verify(t)
                for t in arm_order:
                    self.window(t,'warm',side,WARM)
                    self.window(t,'steady',side,PERIOD)

def main():
    args=full.build.r.parse(__doc__)
    negative()
    check(not args.controller and not args.short_control,'unsupported flag')
    manifest=json.loads((root/'compiled_local.json').read_bytes())
    control(manifest)
    bins,aliases=full.compile_images(args)
    images={k:m for k,(_,m) in bins.items()}
    check(aliases==manifest['aliases'] and images==manifest['images'],'rebuild mismatch')
    data=build_data()
    doc=dict(complete=False,scored=False,scope='offline K780, keyed digest and fixture selection',
        macs_per_launch=MACS,group=N,images=images,aliases=aliases,inputs=[x[3] for x in data],
        checks=[],windows=[],code={k:sha((root/k).read_bytes()) for k in
            ('full.py','dense_fresh.py','reference_full.py','full_trial.py')})
    dest=args.device
    if not dest:
        print('OFFLINE PASS')
        return
    check(dest.parent.is_dir() and not dest.exists(),'new file required')
    print('READY FOR EXCLUSIVE SHORT TEST',now(),flush=True)
    limit=time.monotonic()+args.wait
    while quiet.competing():
        check(time.monotonic()<limit,'busy')
        time.sleep(.4)
    with ExitStack() as es:
        watch=Monitor(es)
        try:
            watch.ready()
            with ExitStack() as gpu:
                Benchmark(gpu,watch,bins,doc).run(data)
            watch.guard(force=True)
            check(watch.card==quiet.health() and watch.seen_self,'device validation')
            doc['complete']=True
        except BaseException as exc:
            doc['reason']=str(exc)
            raise
        finally:
            print('GPU RELEASED',now(),flush=True)
            doc.update(samples=watch.all,rechecks=watch.rechecks,seen=watch.seen_self)
            record(dest,doc)
if __name__=='__main__':main()
