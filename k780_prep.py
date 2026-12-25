"""Independent pair preparation and K780 matrix stage, fixed synthetic data.
Uses no real jobs, targets, network, miner controls, or device setting writes.
No CUDA launches without --device. Keep k780_reorder.cuh and its ISC notice.
"""
from k780_tailstudy import (m,d,C,Path,np,check,os,ExitStack,gzip,json,digest,argparse,
                            verify_guards,random,prepare,ROOT,read)
import time
import itertools

K=65536
SIZE=K*8
N=32
NAMES=['original','lane128','lane64','lane32']
SCREEN=[936001,936007,936013,936029]
TEST=[937001,937013,937019,937031,937037,937043,937049,937061]
SEED=937199


def kernels(source,dll):
    text=d.upstream(source)
    a=text.index('__device__ __forceinline__ unsigned maxnib(')
    b=text.index('__global__ __launch_bounds__(128) void reorder_pairs(',a)
    original=text[b:text.index('} // namespace K780_NS',b)]
    lane=(ROOT/'k780_reorder.cuh').read_text(encoding='utf8')
    check(digest(lane.encode())=='ab98db15a865467c09d4ed1215b51c7a3270e53273b3eb5969ff2c3e0c9d276a','reorder header')
    common='using uint32_t=unsigned; using uint8_t=unsigned char; using Pair=uint2;\n'+text[a:b]
    dll=dll.resolve(strict=True)
    images={}
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        for tag in NAMES:
            nt=128 if tag=='original' else int(tag[4:])
            body=original if tag=='original' else lane
            if nt!=128:
                # Only resize per-warp storage and index groups. Every warp still owns 128 columns.
                check(body.count('blockIdx.x * 4 + w')==1 and body.count('[4][128]')==3,'layout')
                body=body.replace('blockIdx.x * 4 + w','blockIdx.x * '+str(nt//32)+' + w')
                body=body.replace('[4][128]','['+str(nt//32)+'][128]')
            key='__global__ __launch_bounds__(128) void reorder_pairs('
            check(body.count(key)==1,'entry')
            code=common+body.replace(key,'extern "C" __global__ __launch_bounds__('+str(nt)+') void probe(')
            meta={}
            cub,_=d.base.compile_only(lib,code,'-O3',record=meta)
            check(meta['cubin_sha256']==digest(cub),'image')
            images[tag]=(cub,nt,meta)
    return images


def pack(v):
    return np.ascontiguousarray((v[:,:,0]+(v[:,:,1]<<16))<<4)


class Prep:
    def __init__(self,dev,es,images):
        self.dev=dev
        self.f={name:(dev.jit(es,b),nt) for name,(b,nt,_) in images.items()}
        self.src=d.memory(dev,es,SIZE*N)
        self.dest=d.memory(dev,es,SIZE*N+2*16384)
        dev.call('cuMemsetD8_v2',self.dest,0x6d,C.c_size_t(SIZE*N+32768))
        self.base=d.u64(self.dest.value+16384)
        self.args=[]
        for i in range(N):
            v=[d.u64(self.base.value+i*SIZE),d.i32(K)]
            self.args.append((v,(d.ptr*2)(*(C.addressof(x) for x in v))))
        self.host=np.empty((N,K,2),np.uint32)

    def load(self,raw,expected):
        self.expected=expected
        self.host[:]=raw
        self.dev.call('cuMemcpyHtoD_v2',self.src,d.ptr(self.host.ctypes.data),C.c_size_t(self.host.nbytes))

    def reset(self,n):
        self.dev.call('cuMemcpyDtoDAsync_v2',self.base,self.src,C.c_size_t(n*SIZE),self.dev.stream)

    def launch(self,tag,n):
        f,nt=self.f[tag]
        for i in range(n):
            self.dev.call('cuLaunchKernel',f,K//(128*(nt//32)),1,1,nt,1,1,0,self.dev.stream,self.args[i][1],None)

    def verify(self,n):
        self.dev.call('cuMemcpyDtoH_v2',d.ptr(self.host.ctypes.data),self.base,C.c_size_t(n*SIZE))
        check(np.all(self.host[:n]==self.expected),'permutation mismatch')
        guard=np.empty(16384,np.uint8)
        for addr in [self.dest.value,self.base.value+SIZE*N]:
            self.dev.call('cuMemcpyDtoH_v2',d.ptr(guard.ctypes.data),d.u64(addr),C.c_size_t(16384))
            check((guard==0x6d).all(),'guard')

    def timed(self,tag,n,stage,data,combo=False):
        c=self.dev.call
        self.reset(n)
        data.clear()
        # Queue behind an untimed K780. Avoid timing the launch cost alone on an idle stream.
        def matrix():
            c('cuLaunchKernel',stage.func,stage.blocks,1,1,stage.nt,1,1,stage.sh,self.dev.stream,data.argv,None)
        ptr=data.p.pairs
        matrix()
        if combo:
            check(n==1,'single preparation')
            data.p.pairs=self.base.value
            data.clear()
        c('cuEventRecord',self.dev.start,self.dev.stream)
        self.launch(tag,n)
        if combo:matrix()
        c('cuEventRecord',self.dev.end,self.dev.stream)
        c('cuEventSynchronize',self.dev.end)
        data.p.pairs=ptr
        ms=C.c_float()
        c('cuEventElapsedTime',d.ref(ms),self.dev.start,self.dev.end)
        check(0<ms.value<550,'timing')
        self.verify(n)
        return ms.value


def benchmark(dev,meter,stage,prep):
    rng=random.Random(SEED)
    def trial(seed,group,confirm):
        with ExitStack() as es:
            data=d.Data(dev,es,1360,K,seed,'random')
            raw=pack(data.offsets)
            data.offsets=d.reorder(data.offsets)
            greedy=pack(data.offsets)
            dev.call('cuMemcpyHtoD_v2',d.u64(data.p.pairs),d.ptr(greedy.ctypes.data),C.c_size_t(SIZE))
            check(stage.blocks==170,'baseline')
            prep.load(raw,greedy)
            verify=verify_guards(dev,es,data)
            data.clear()
            stage.run(data)
            expected=verify().copy()
            out=dict(seed=seed,raw=digest(raw),greedy=digest(greedy),trace=digest(expected),rows=[])
            for name in group:
                prep.timed(name,1,stage,data,True)
                verify(expected)
                meter.sample()
            # Each candidate occurs equally often in each slot.
            if confirm:
                order=group.copy()
                rng.shuffle(order)
                orders=[order,order[::-1],order[::-1],order]
            else:orders=m.balanced(rng,group)
            for combo in ([False,True] if confirm else [False]):
                n=1 if combo else N
                for j,order in enumerate(orders):
                    for name in order:
                        ms=prep.timed(name,n,stage,data,combo)
                        if combo:verify(expected)
                        out['rows'].append(dict(tag=name,n=n,combo=combo,rep=j,ms=ms,**meter.sample()))
            print('checked',seed,flush=True)
            return out
    screen=[trial(seed,NAMES,False) for seed in SCREEN]
    winner=min(NAMES[1:],key=lambda k:sum(r['ms'] for t in screen for r in t['rows'] if r['tag']==k))
    tests=[trial(seed,['original',winner],True) for seed in TEST]
    return dict(screen=screen,winner=winner,tests=tests)


def schedule(seed):
    rng=random.Random(seed)
    for rep in range(8):
        cases=list(itertools.product(('int8','fp4'),(1,8,32)))
        rng.shuffle(cases)
        for prime,n in cases:
            flags=[0,1]*85
            rng.shuffle(flags)
            for inv in (0,1):
                order=['none','before','after']
                rng.shuffle(order)
                for pos in order:
                    yield rep,prime,n,inv,pos,[b^inv for b in flags]


class Order:
    """Time the same two independent tasks in both orders after the history prefix."""
    def __init__(self,dev,es,prep):
        self.dev=dev
        self.prep=prep
        self.count=None
        self.item=None
        self.log=[]
        self.mid=[d.ptr(),d.ptr()]
        for e in self.mid:
            dev.call('cuEventCreate',d.ref(e),0)
            es.callback(dev.call,'cuEventDestroy_v2',e)

    def __getattr__(self,k):return getattr(self.dev,k)

    def call(self,fn,*args):
        c=self.dev.call
        if self.item is None:return c(fn,*args)
        n,pos=self.item
        if fn=='cuEventRecord' and args[0] is self.dev.start:
            check(self.count is None,'overlap')
            self.count=0
            self.prep.reset(n)
        c(fn,*args)
        if fn=='cuLaunchKernel':
            self.count+=1
            if self.count==1:
                c('cuEventRecord',self.mid[0],self.dev.stream)
                if pos=='before':
                    self.prep.launch('original',n)
                    c('cuEventRecord',self.mid[1],self.dev.stream)
            elif self.count==2 and pos=='after':
                c('cuEventRecord',self.mid[1],self.dev.stream)
                self.prep.launch('original',n)
        if fn=='cuEventElapsedTime':
            check(self.count==2,'kernel count')
            events=[self.dev.start,self.mid[0]]+([] if pos=='none' else [self.mid[1]])+[self.dev.end]
            split=[]
            for x,y in zip(events,events[1:]):
                ms=C.c_float()
                c('cuEventElapsedTime',d.ref(ms),x,y)
                check(0<ms.value<550,'event time')
                split.append(ms.value)
            if pos!='none':self.prep.verify(n)
            self.log.append(dict(n=n,pos=pos,split=split))
            self.count=None


def order_test(dev,meter,stage,prep,inputs,prefix):
    with ExitStack() as es:
        target=Order(dev,es,prep)
        prior=(m.SEED,m.schedule)
        def factory(seed):
            for rep,prime,n,inv,pos,flags in schedule(seed):
                target.item=n,pos
                yield rep,1600000,prime,inv,np.asarray(flags,np.uint32)
        try:
            m.SEED,m.schedule=SEED,factory
            out=m.handoff(target,es,meter,inputs,prefix,stage)
        finally:
            m.SEED,m.schedule=prior
        check(len(out['rows'])==len(target.log)==288 and out['negative']==[0]*5,'design')
        check(out['trace']==read('k780_handoff.json.gz')['trace'],'trace')
        for row,log in zip(out['rows'],target.log):
            check(abs(sum(log['split'])-row['ms'])<.001,'event sum')
            row.update(log)
        return dict(negative=out['negative'],rows=out['rows'],trace=out['trace'],source_seed=TEST[-1])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('inputs',type=Path)
    p.add_argument('--device',type=Path)
    a=p.parse_args()
    prefix,fixed=prepare(a.source,a.nvrtc,a.inputs)
    images=kernels(a.source,a.nvrtc)
    print('compiled',[(k,len(v[0])) for k,v in images.items()],flush=True)
    if not a.device:return
    check(not a.device.exists(),'fresh output')
    info=d.gpu()
    check(info['gpu']=='NVIDIA GeForce RTX 5090 D v2','model')
    out=dict(gpu=info['gpu'],driver=info['driver'],profiles={k:v[2] for k,v in images.items()},
             plan=digest((ROOT/'k780_prep_plan.txt').read_bytes().replace(b'\r\n',b'\n')),
             fixed={k:digest(v[0]) for k,v in fixed.items()},prefix=digest(prefix[0]))
    with ExitStack() as es:
        meter=d.Meter(es)
        out['idle']=d.wait_idle(meter,150)
        dev=d.Device(es)
        check(dev.nsm==170,'device')
        stage=d.Loop(dev,es,*fixed['upstream'])
        prep=Prep(dev,es,images)
        out['benchmark']=benchmark(dev,meter,stage,prep)
        out['order']=order_test(dev,meter,stage,prep,a.inputs,prefix)
        out['last']=meter.sample()
    with a.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(out,separators=(',',':'),allow_nan=False).encode(),compresslevel=3,mtime=0))
    print('PREP DONE',flush=True)


if __name__=='__main__':main()
