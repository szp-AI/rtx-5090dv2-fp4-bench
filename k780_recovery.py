"""Fixed work and randomized spacing on one 170-SM RTX 5090 D v2.
Compile by default. No network, clocks, privilege changes, jobs or miner control.
Optional sweep uses a separate, operator-started limited clock controller.
"""
from contextlib import ExitStack
from pathlib import Path
import argparse, base64, ctypes as C, gzip, json, os, random, re, subprocess, tempfile, time
import numpy as np
import k780_progress as p
from k780_progress import (N, NT, d, h, check, digest, read, verify_guards, build_one)

STAGES=(0,1200,1350,1500,1650,1800,1950,2100,2250,2400,2550,2700)
MHZ=STAGES+STAGES[::-1]
GAPS=(0,64,128,256,512,1024)
WORK=(30,40,48,50,52,56)
SHORT_WORK=(30,40,48,50,52,53,54,56)
BASE=81131
EXPECTED='2dd9a70f30d07de48b998d6e26cff2f30f831cac01eb45dd5ae2fd90b098a683'
DLL='d9adefe6df8a585ddbfabeab4a3a374d7601faf32d31316df933be71bcb14240'
DUMP='0c9ec320a015c60022d3994327acfd1832b4531280da8a2cecc3f6f7fbf26282'
SLEEP=r"""
extern "C" __global__ void probe(unsigned long long *out, unsigned delay){
    // Only one lane of one warp. No synchronization with the other 169 SMs.
    unsigned long long start,stop;
    unsigned sm,startclock,endclock;
    asm volatile("mov.u32 %0, %%smid;" : "=r"(sm));
    asm volatile("mov.u32 %0, %%clock;" : "=r"(startclock));
    asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(start));
    do{
        asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(stop));
    }while(stop-start<delay);
    asm volatile("mov.u32 %0, %%clock;" : "=r"(endclock));
    out[0]=start;out[1]=stop;out[2]=sm;out[3]=endclock-startclock;
}
"""


def fixed():
    # Each selected warp performs 'duration' fixed groups of 2048 MMA instructions.
    # Test gives the number of scalar groups in other SMs. Both are kernel inputs.
    src=h.source()
    a=src.index('    const unsigned long long limit=')
    b=src.index('        unsigned a = bad',a)
    c=src.index('        if(segment==0){',b)
    e=src.index('    unsigned n=__syncthreads_count',c)
    return src[:a]+"""    const unsigned count=chosen ? duration : test;
    const unsigned op=chosen ? treatment : 0;
    unsigned warm=0;
    #pragma unroll 1
    for(unsigned j=0;j<count;++j){
"""+src[b:c]+"""        ++warm;
    }
    stamp(1);
"""+src[e:]


def prepare(args,extra=None):
    dll=args.nvrtc.resolve(strict=True)
    dump=args.cuobjdump.resolve(strict=True)
    check(digest(dll.read_bytes())==DLL and digest(dump.read_bytes())==DUMP,'compiler inputs')
    _,images=p.t.prepare(args.source,dll,args.inputs)
    images={k:v for k,v in images.items() if k in ('upstream','watch16')}
    with os.add_dll_directory(str(dll.parent)), tempfile.TemporaryDirectory() as subdir:
        lib=C.CDLL(str(dll))
        if extra:extra(args,lib,images)
        for key,s in [('fixed',fixed()),('delay',SLEEP)]:
            meta={}
            cub,log=d.base.compile_only(lib,s,'-O3',record=meta)
            check(digest(cub)==meta['cubin_sha256'],'compile')
            images[key]=(cub,dict(compile_audit=meta))
        for key,(cub,meta) in images.items():
            f=Path(subdir)/(key+'.cubin')
            f.write_bytes(cub)
            dumptext=subprocess.check_output([str(dump),'--dump-sass',str(f)],text=True,timeout=20)
            ops=[l.split('*/')[1].strip() for l in dumptext.splitlines()
                 if re.match(r'\s*/\*[A-Fa-f0-9]+\*/',l)]
            meta['static']={op:sum(op in l for l in ops) for op in
                           ('IMMA.','HMMA.','F8F6F4','QMMA','BAR.SYNC','GLOBALTIMER','CLOCK')}
            if key=='fixed':
                # Older captures have no OMMA field. Recheck the identical cubin.
                for token in ('IMMA.16832.U8.U8','OMMA.SF.SP.168128.F32.E2M1.E2M1.UE4M3.4X',
                              'HMMA.16816.F16','HMMA.16816.F32'):
                    check(sum(line.startswith(token+' ') for line in ops)==32,'prefix '+token)
                check(meta['compile_audit']['cubin_sha256']=='23844826b295a18837c41ea5c584a615b6ca45daaede303379c6f7542f318614','fixed image')
            if key in ('upstream','watch16','lite'):check(meta['static']['IMMA.']==480,'matrix shape')
            print(key,meta['static'],meta.get('regs'),meta.get('stores'),flush=True)
    return images


def pack(q):
    return base64.b64encode(np.ascontiguousarray(q,dtype='<u4').tobytes()).decode('ascii')


def mask_for(seed):
    g=random.Random(seed)
    mask=[1,0]*85
    g.shuffle(mask)
    return np.array(mask,dtype=np.uint32)


def schedule(seed,passes,repeat,focused=False,short=False):
    # Exact reverse order for the second pass. Each mask sees all delays.
    rng=random.Random(seed)
    cases=[(n,t,j) for n in (SHORT_WORK if short else WORK) for t in ('int8','fp4') for j in range(repeat)]
    if focused:
        cases.extend([(52,'scalar',j) for j in range(repeat)])
        cases.extend([(26,'h32',j) for j in range(repeat)])
    rng.shuffle(cases)
    out=[]
    for n,t,j in cases:
        order=list(((-1,)+GAPS) if short else GAPS)
        rng.shuffle(order)
        mask=rng.randrange(1,2**31)
        first=rng.randrange(2)
        for inv in (first,first^1):
            for gap in (order if inv==first else order[::-1]):
                out.append((t,n,gap,mask,inv))
    return out if passes==0 else out[::-1]


def write_new(path,payload):
    data=gzip.compress(json.dumps(payload,separators=(',',':'),allow_nan=False).encode(),compresslevel=3,mtime=0)
    with path.open('xb') as f:f.write(data)


class Bench:
    def __init__(self,dev,es,meter,images):
        self.dev=dev
        self.meter=meter
        c=self.c=dev.call
        self.loops={k:d.Loop(dev,es,*v) for k,v in images.items() if k not in ('fixed','delay')}
        check(dev.nsm==N and all(x.blocks==170 and x.nt==256 for x in self.loops.values()),'SM geometry')
        self.f=dev.jit(es,images['fixed'][0])
        self.delay=dev.jit(es,images['delay'][0])
        c('cuFuncSetAttribute',self.f,8,65536)
        a=d.i32()
        c('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(a),self.f,NT,C.c_size_t(65536))
        check(a.value==1,'occupancy')
        self.events=[]
        for _ in range(4):
            e=d.ptr()
            c('cuEventCreate',d.ref(e),0)
            es.callback(c,'cuEventDestroy_v2',e)
            self.events.append(e)
        self.buffers={}
        for key,shape,kind in [('ctrl',(N,4),np.uint32),('prior',(N,h.SAMPLES,2),np.uint64),
                               ('delay',(4,),np.uint64),('marks',(N,9,2),np.uint64)]:
            self.alloc(es,key,shape,kind)
        self.maskdev=d.memory(dev,es,N*4)
        self.data=x=d.Data(dev,es,N,16384,BASE,'greedy')
        self.verify=verify_guards(dev,es,x)
        x.clear()
        self.loops['upstream'].run(x)
        self.expected=self.verify().copy()
        check(digest(self.expected)==EXPECTED,'prevalidated full CPU trace')
        x.p.count=self.buffers['marks'][1].value
        self.deadline=time.monotonic()+210

    def alloc(self,es,key,shape,dtype):
        host=np.empty(shape,dtype)
        buf=np.empty(host.nbytes+16384,np.uint8)
        place=d.memory(self.dev,es,buf.nbytes)
        self.buffers[key]=(place,d.u64(place.value+8192),buf,buf[8192:-8192].view(dtype).reshape(shape))

    def begin(self,keys):
        for k in keys:
            a,_,b,_=self.buffers[k]
            self.c('cuMemsetD8Async',a,0x97,C.c_size_t(b.nbytes),self.dev.stream)

    def fetch(self,keys):
        for k in keys:
            a,_,b,_=self.buffers[k]
            self.c('cuMemcpyDtoH_v2',d.ptr(b.ctypes.data),a,C.c_size_t(b.nbytes))
            check(np.all(b[:8192]==151) and np.all(b[-8192:]==151),'buffer guard '+k)

    def elapsed(self,i,j):
        ms=C.c_float()
        self.c('cuEventElapsedTime',d.ref(ms),self.events[i],self.events[j])
        check(0<=ms.value<150,'bounded event')
        return round(ms.value*1e6)

    def timed(self,mode,gap,argv,av):
        c=self.c
        stream=self.dev.stream
        def record(j):c('cuEventRecord',self.events[j],stream)
        record(0)
        c('cuLaunchKernel',self.f,N,1,1,NT,1,1,65536,stream,argv,None)
        record(1)
        if gap>=0:
            c('cuLaunchKernel',self.delay,1,1,1,1,1,1,0,stream,av,None)
            record(2)
        if mode!='none':
            w=self.loops[mode]
            c('cuLaunchKernel',w.func,N,1,1,NT,1,1,w.sh,stream,self.data.argv,None)
            record(3)
        last=1 if mode=='none' else 3
        c('cuEventSynchronize',self.events[last])
        ev=[self.elapsed(0,1),self.elapsed(1,2) if gap>=0 else 0,
            self.elapsed(2 if gap>=0 else 1,3) if last==3 else 0,self.elapsed(0,last)]
        return ev

    def one(self,tag,n,gap,mask_seed,inv,mode='watch16',bad=False,all_sm=False,short=False):
        check(time.monotonic()<self.deadline,'session timeout')
        dev=self.dev
        c=self.c
        mask=np.ones(N,np.uint32) if all_sm else mask_for(mask_seed)^inv
        others=10 if short and tag!='scalar' else (2*n if tag=='h32' else n)
        check(tag in h.MODES and 0<n<=512 and -1<=gap<=1024,'requested shape')
        c('cuMemcpyHtoD_v2',self.maskdev,d.ptr(mask.ctypes.data),C.c_size_t(mask.nbytes))
        b=self.buffers
        keys=['ctrl','prior']+(['delay'] if gap>=0 else [])+(['marks'] if mode not in ('none','upstream') else [])
        if mode=='lite':keys+=self.extra_keys
        self.begin(keys)
        if mode!='none':self.data.clear()
        args=[b['ctrl'][1],b['prior'][1],self.maskdev]+[d.u32(k) for k in
              (h.MODES.index(tag),others,n,h.A,h.B,0x22222222,0x3c003c00,0x44444444,0x38383838)]
        args+=[C.c_float(0 if bad else 1),d.u32(bad)]
        argv=(d.ptr*len(args))(*(C.addressof(k) for k in args))
        ns=d.u32(max(0,gap)*1000)
        av=(d.ptr*2)(C.addressof(b['delay'][1]),C.addressof(ns))
        ev=self.timed(mode,gap,argv,av)
        check(abs(sum(ev[:3])-ev[3])<32,'event sum')
        self.fetch(keys)
        ctrl=b['ctrl'][3]
        prior=b['prior'][3]
        check((ctrl[:,0]==(0 if bad else NT)).all(),'lane check')
        check(np.all(prior[:,2:]==0x9797979797979797),'extra stamps')
        def order(q):
            ids=q[:,:,1]>>32
            check(np.all(ids==ids[:,0:1]) and set(ids[:,0])==set(range(N)),'SM map')
            return np.argsort(ids[:,0])
        idx=order(prior[:,:2])
        check((ctrl[idx,3]==np.arange(N)).all() and (ctrl[idx,2]==mask).all(),'mask')
        check(np.array_equal(ctrl[idx,1],np.where(mask,n,others)),'instruction count')
        a=prior[idx,:2,0].astype(np.int64)
        dc=((prior[idx,1,1]-prior[idx,0,1])&0xffffffff).astype(np.int64)
        origin=a.min()
        check(np.min(a[:,1]-a[:,0])>0 and dc.min()>0,'prefix timestamps')
        q=dict(tag=tag,n=n,gap=gap,mask=mask_seed,inv=inv,mode=mode,ev=ev,lanes=int(ctrl[:,0].sum()),
               prior=pack(np.column_stack((a-origin,dc))),**self.meter.sample())
        bound=a.max()
        if gap>=0:
            v=b['delay'][3].astype(np.int64)
            check(v[0]>=bound and v[1]-v[0]>=gap*1000 and 0<=v[2]<N,'spacer')
            bound=v[1]
            q['spacer']=[int(v[0]-origin),int(v[1]-origin),int(v[2]),int(v[3])]
        if mode!='none':self.verify(self.expected)
        if 'marks' in keys:
            mark=b['marks'][3]
            j=order(mark)
            t=mark[j,:,0].astype(np.int64)
            ticks=(mark[j,:,1]&0xffffffff).astype(np.int64)
            check(t.min()>=bound and np.diff(t).min()>0 and t.max()-origin<150000000,'K780 stamps')
            q['t']=pack(t[:,[0,4,8]]-origin)
            q['cycles']=pack((ticks[:,[4,8]]-ticks[:,0:1])&0xffffffff)
            if mode=='lite':self.lite(q,t,ticks,j,origin)
        return q

def validate(b):
    rows=[]
    for tag in h.MODES:
        for bad in (True,False):
            q=b.one(tag,4,0,142867,0,'watch16',bad=bad)
            rows.append([tag,bad,q['lanes']])
    return rows


def pure(b,rep):
    # Same work at every frequency. 160 groups at 8 warps per SM.
    order=['int8','fp4','h16','h32']
    if rep:order.reverse()
    out=[]
    for j in range(3):
        for tag in order[j:]+order[:j]:
            n=80 if tag=='h32' else 160
            out.append(b.one(tag,n,-1,0,0,'none',all_sm=True))
    return out


def wait_file(folder,name,timeout):
    limit=time.monotonic()+timeout
    while time.monotonic()<limit:
        check(not (folder/'error').exists(),'clock controller error')
        if (folder/'done').exists():
            check(name=='ok23' and (folder/name).is_file(),'clock controller stopped')
        if (folder/name).is_file():return
        time.sleep(.04)
    raise RuntimeError('clock timeout '+name)


def marker(folder,name):
    with (folder/name).open('xb') as f:f.write(b'1')


def run_rows(b,plan,short=False):
    rows=[]
    for t,n,g,m,i in plan:
        time.sleep(.004)
        rows.append(b.one(t,n,g,m,i,short=short))
    return rows


def run(b,result,path,folder):
    short=b.short or folder is not None
    result['short']=short
    result['negative_and_positive']=validate(b)
    print('PASS 43520 lanes, CPU target and guards',flush=True)
    if folder is None:
        result['stages']=[]
        for side in (0,1):
            r=dict(mhz=0,side=side,pure=pure(b,side))
            plan=schedule(920117 if not short else 920201,side,4,True,short)
            r['rows']=run_rows(b,plan,short)
            print('default side',side,len(plan),flush=True)
            result['stages'].append(r)
        return
    wait_file(folder,'ready',15)
    result['stages']=[]
    try:
        for i,mhz in enumerate(MHZ):
            side=int(i>=len(STAGES))
            marker(folder,'go'+str(i))
            wait_file(folder,'ok'+str(i),7)
            time.sleep(.18)
            for j in range(3):
                b.one('int8',110,-1,0,0,'none',all_sm=True)
            r=dict(mhz=mhz,side=side,pure=pure(b,side))
            r['rows']=run_rows(b,schedule(921151,side,1,short=True),True)
            result['stages'].append(r)
            med=float(np.median([row['clock'] for row in r['rows']]))
            print('stage',i,mhz,'median',med,'MHz',flush=True)
            write_new(path.with_suffix('.block'+str(i)),r)
            if mhz:check(abs(med-mhz)<=80,'actual frequency out of range')
    finally:
        marker(folder,'stop')
    end=time.monotonic()+6
    while not (folder/'done').is_file() and time.monotonic()<end:time.sleep(.08)
    check((folder/'done').is_file() and not (folder/'error').is_file(),'check clock reset')


def parse(note):
    cli=argparse.ArgumentParser(description=note)
    for k in ('source','nvrtc','inputs','cuobjdump'):cli.add_argument(k,type=Path)
    cli.add_argument('--device',type=Path)
    cli.add_argument('--controller',type=Path)
    cli.add_argument('--short-control',action='store_true')
    cli.add_argument('--wait',type=int,default=180)
    args=cli.parse_args()
    check(5<=args.wait<=480 and (not args.device or not args.device.exists()),'time or path')
    return args


def launch(args,images,bench=Bench,runner=run):
    if not args.device:return
    info=d.gpu()
    check(info['driver']=='595.79' and info['gpu']=='NVIDIA GeForce RTX 5090 D v2','target')
    out=dict(gpu=info['gpu'],driver=info['driver'],profiles={k:m for k,(_,m) in images.items()},
             cpu_sha256=EXPECTED)
    with ExitStack() as es:
        meter=d.Meter(es)
        if args.controller:wait_file(args.controller,'ready',args.wait)
        out['idle']=d.wait_idle(meter,args.wait)
        dev=d.Device(es)
        b=bench(dev,es,meter,images)
        b.short=args.short_control
        runner(b,out,args.device,args.controller)
        out['last']=meter.sample()
    print('GPU DONE',flush=True)
    write_new(args.device,out)


if __name__=='__main__':
    cfg=parse(__doc__)
    launch(cfg,prepare(cfg))
