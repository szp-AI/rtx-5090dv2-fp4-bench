"""Held-out handoffs, scheduling and finite sustained controls. Windows x64.
CPU-only by default. GPU mode needs an idle device and a pre-existing 400 W cap.
No pool connection, driver setting, miner action or proof construction.
"""
import k780_handoff as m
from k780_scope import (d, C, Path, np, check, os, ExitStack, gzip, json, digest, argparse,
                        verify_guards, balanced, attach, build_one, trace, random)
from k780_bridge import generate, A, B, P, NI
import time

ROOT=Path(__file__).resolve().parent
A_SEEDS=[910301,910313,910321,910327,910339,910349]
B_SEEDS=[910307,910315,910323,910331,910343,910357]
SCREEN=[912311,912317,912329,912331,912347,912353]
CONFIRM=[913301,913309,913321,913327,913339,913343]
GRIDS=[170,340,680,1360]

def read(name):
    with gzip.open(ROOT/name) as f:return json.load(f)


def prepare(src,dll,folder):
    ref=read('k780_bridgeA.json.gz')['profiles']
    old=read('k780_handoff.json.gz')
    dll=dll.resolve(strict=True)
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ['PATH']
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        prefix=m.h.source().replace('112+16 && segment<=16','112+0 && segment<=0')
        meta={}
        cub,_=d.base.compile_only(lib,prefix,'-O3',record=meta)
        check(digest(cub)==old['meta']['cubin_sha256']==meta['cubin_sha256'],'prefix drift')
        images={}
        for tag in ('upstream','watch16','int8','fp4'):
            path=folder/(tag+'.cubin')
            if path.is_file():payload=path.read_bytes()
            elif tag in ('upstream','watch16'):
                code,nt,sh=d.render(d.upstream(src),'upstream',None)
                if tag=='watch16':code=trace(code,16)
                payload,_=build_one(lib,code,nt,sh)
            else:
                payload,_=d.base.compile_only(lib,generate(tag),'-O3',record={})
            check(digest(payload)==ref[tag]['module_input_sha256'],'image drift '+tag)
            if not path.is_file():
                folder.mkdir(parents=True,exist_ok=True)
                with path.open('xb') as f:f.write(payload)
            images[tag]=(payload,ref[tag])
    return (cub,meta),images


class SplitEvents:
    """Add an event only on the second launch in a bracketed pair.
    Loop.run on the real device bypasses this wrapper, including the reference.
    """
    def __init__(self,dev,stack):
        self.dev=dev
        self.middle=d.ptr()
        self.dev.call('cuEventCreate',d.ref(self.middle),0)
        stack.callback(self.dev.call,'cuEventDestroy_v2',self.middle)
        self.count=None
        self.results=[]

    def __getattr__(self,k):return getattr(self.dev,k)

    def call(self,fn,*a):
        c=self.dev.call
        if fn=='cuEventRecord' and a[0] is self.dev.start:
            check(self.count is None,'nested pair')
            self.count=0
        if fn=='cuLaunchKernel' and self.count is not None:
            self.count+=1
            if self.count==2:c('cuEventRecord',self.middle,self.dev.stream)
        c(fn,*a)
        if fn=='cuEventElapsedTime' and self.count is not None:
            check(self.count==2 and a[1] is self.dev.start and a[2] is self.dev.end,'pairing')
            timing=[]
            for x,y in [(self.dev.start,self.middle),(self.middle,self.dev.end)]:
                ms=C.c_float()
                c('cuEventElapsedTime',d.ref(ms),x,y)
                check(0<ms.value<550,'split time')
                timing.append(ms.value)
            self.results.append(timing)
            self.count=None


def batches(dev,meter,folder,prefix,baseline):
    ans=[]
    old=read('k780_handoff.json.gz')
    seed=m.SEED
    try:
        for i,pair in enumerate(zip(A_SEEDS,B_SEEDS)):
            for m.SEED in (pair[::-1] if i%2 else pair):
                bracket=m.SEED in B_SEEDS
                with ExitStack() as sub:
                    target=SplitEvents(dev,sub) if bracket else dev
                    obj=m.handoff(target,sub,meter,folder,prefix,baseline)
                    check(obj['negative']==[0]*5 and len(obj['rows'])==200,'schedule')
                    check(obj['trace']==old['trace'] and obj['image']==old['image'],'trace')
                    if bracket:
                        check(len(target.results)==205,'unmatched events')
                        for row,times in zip(obj['rows'],target.results[5:]):
                            check(abs(sum(times)-row['ms'])<0.001,'event sum')
                            row['split_ms']=times
                    rows=[r for r in obj['rows'] if r['delay']==1600000 and r['prime'] in ('int8','fp4')]
                    check(len(rows)==40,'size')
                    ans.append(dict(arm='B' if bracket else 'A',seed=m.SEED,trace=obj['trace'],
                                    negatives=obj['negative'],checked=len(obj['rows']),rows=rows))
    finally:m.SEED=seed
    return ans


def grids(dev,meter,loops):
    rng=random.Random(911000)
    base,watch=loops['upstream'],loops['watch16']
    def one(seed,names,n,confirm):
        with ExitStack() as sub:
            data=d.Data(dev,sub,1360,65536,seed,'greedy')
            verify=verify_guards(dev,sub,data)
            base.blocks=170
            data.clear()
            base.run(data)
            ref=verify().copy()
            result=dict(seed=seed,ops=data.ops,reference=digest(ref),samples=[],probes=[])
            for grid in names:
                base.blocks=grid
                data.clear()
                base.run(data)
                verify(ref)
                meter.sample()
            orders=balanced(rng,names)
            if not confirm:
                for grid in names:
                    base.blocks=grid
                    base.run(data,3)
                    meter.sample()
            for j,order in enumerate(orders):
                for grid in order:
                    base.blocks=grid
                    data.clear()
                    ms=base.run(data,n)
                    verify(ref)
                    result['samples'].append(dict(run=j,blocks=grid,n=n,ms=ms,**meter.sample()))
            if not confirm:
                reset,fetch=attach(dev,sub,data)
                order=list(names)
                rng.shuffle(order)
                for grid in order:
                    watch.blocks=grid
                    reset()
                    data.clear()
                    ms=watch.run(data)
                    verify(ref)
                    rec=fetch(16)
                    check(rec['moves']==0,'moved CTA')
                    # Endpoints for all tiles suffice for the load-balance test.
                    result['probes'].append(dict(blocks=grid,ms=ms,sm=rec['sm'],start=rec['start'],
                                             spans=np.sum(rec['ns'],axis=1).tolist(),**meter.sample()))
            print('grid',seed,flush=True)
            return result
    screen=[one(seed,GRIDS,4,False) for seed in SCREEN]
    winner=min(GRIDS[1:],key=lambda g:sum(x['ms'] for t in screen for x in t['samples'] if x['blocks']==g))
    confirm=[one(seed,[170,winner],10,True) for seed in CONFIRM]
    base.blocks=watch.blocks=170
    return dict(screen=screen,winner=winner,confirm=confirm)

def sustained(dev,meter,loops,images,tag):
    c=dev.call
    with ExitStack() as sub:
        if tag=='upstream':
            data=d.Data(dev,sub,1360,65536,81131,'greedy')
            verify=verify_guards(dev,sub,data)
            loop=loops[tag]
            check(loop.blocks==170,'baseline')
            data.clear()
            loop.run(data)
            expected=verify().copy()
            check(digest(expected)==read('k780_bridgeA.json.gz')['trace'],'reference')
            n,ops=8,data.ops
            def run():
                return loop.run(data,n)
        else:
            sh=65536
            f=dev.jit(sub,images[tag][0])
            c('cuFuncSetAttribute',f,8,sh)
            active=d.i32()
            c('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(active),f,256,C.c_size_t(sh))
            check(active.value==1,'occupancy')
            buf=d.memory(dev,sub,170*(P+1)*16)
            a,b=(A,B) if tag=='int8' else (0x22222222,)*2
            n,ops=16,170*8*P*NI*32*(8192 if tag=='int8' else 32768)
            def run(wrong=False):
                args=[dev.out,buf,d.u32(0 if wrong else a),d.u32(b),d.u32(0x44444444),
                      d.u32(0x38383838),C.c_float(0 if wrong else 1)]
                argv=(d.ptr*len(args))(*(C.addressof(k) for k in args))
                c('cuMemsetD8Async',dev.out,0,C.c_size_t(4),dev.stream)
                ms=d.interval(dev,f,170,256,sh,argv,n)
                count=d.u32()
                c('cuMemcpyDtoH_v2',d.ref(count),dev.out,C.c_size_t(4))
                check(count.value==(0 if wrong else 170*256*n),'bad lanes')
                return ms
            run(True)
        run()
        meter.sample()
        out=dict(tag=tag,n=n,ops=ops,rows=[])
        start=time.perf_counter()
        while True:
            ms=run()
            point=meter.sample()
            t=time.perf_counter()-start
            out['rows'].append(dict(ms=ms,t=t,**point))
            if t>=60:break
        if tag=='upstream':verify(expected)
        total=len(out['rows'])*n*ops/1e12
        print('60 s',tag,len(out['rows']),round(total/t,3),'wall TOPS',flush=True)
        return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('inputs',type=Path)
    p.add_argument('--device',type=Path,help='Fresh .json.gz output. Requires idle GPU.')
    cfg=p.parse_args()
    prefix,images=prepare(cfg.source,cfg.nvrtc,cfg.inputs)
    plan=digest((ROOT/'k780_tailstudy_plan.txt').read_bytes().replace(b'\r\n',b'\n'))
    print('Images checked. Protocol',plan,flush=True)
    if cfg.device is None:return
    check(not cfg.device.exists(),'new output required')
    info=d.gpu()
    check(info['gpu']=='NVIDIA GeForce RTX 5090 D v2','device model')
    out=dict(plan=plan,gpu=info['gpu'],driver=info['driver'],prefix=digest(prefix[0]),
             images={k:digest(v[0]) for k,v in images.items()})
    with ExitStack() as es:
        meter=d.Meter(es)
        out['idle']=d.wait_idle(meter,180)
        dev=d.Device(es)
        check(dev.nsm==170,'SM count')
        loops={k:d.Loop(dev,es,*images[k]) for k in ('upstream','watch16')}
        out['batches']=batches(dev,meter,cfg.inputs,prefix,loops['upstream'])
        out['grid']=grids(dev,meter,loops)
        out['steady']=[sustained(dev,meter,loops,images,t) for t in ('upstream','int8','fp4')]
        out['last']=meter.sample()
    print('GPU DONE',flush=True)
    with cfg.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(out,separators=(',',':'),allow_nan=False).encode(),compresslevel=3,mtime=0))
    print('SAVED',cfg.device.name,flush=True)


if __name__=='__main__':main()
