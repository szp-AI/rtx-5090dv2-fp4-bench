"""Single-card short wall windows. No pool access, power, clock, or miner control."""
from k780_inputs32 import make,SEEDS,sha
from k780_build32 import compile_all,KINDS,ROOT,issue,d,r,check,digest
import numpy as np
import ctypes as C
from contextlib import ExitStack
from pathlib import Path
import random,sys,time,os,json,gzip
from k780_tile25 import device_free
clock=time.perf_counter_ns
DEPTH={'k':4,'mix':32,'fp':48}
REPEAT={'k':14,'mix':12,'fp':16}
PAD=16384
LIMIT=400
SM=170


def schedule():
    rng=random.Random(3288581)
    for j in range(len(SEEDS)):
        groups=list(KINDS)
        rng.shuffle(groups)
        for kind in groups:
            arms=list(KINDS[kind])
            rng.shuffle(arms)
            for sign,seq in enumerate((arms,arms[::-1])):
                for tag in seq:
                    yield j,kind,sign,tag


def energy(meter):
    val=C.c_ulonglong()
    a=clock()
    rc=meter.lib.nvmlDeviceGetTotalEnergyConsumption(meter.handle,C.byref(val))
    b=clock()
    check(rc==0 and val.value>0,'energy counter')
    return (a+b)//2,val.value,b-a


def load(dev,es,cub,meta):
    check(digest(cub)==meta['cubin_sha256'],'cubin drift')
    c=dev.call
    mod,fn=d.ptr(),d.ptr()
    c('cuModuleLoadData',C.byref(mod),C.c_char_p(cub))
    es.callback(c,'cuModuleUnload',mod)
    c('cuModuleGetFunction',C.byref(fn),mod,meta['entry'].encode())
    if meta['smem']:c('cuFuncSetAttribute',fn,8,meta['smem'])
    x=d.i32()
    c('cuFuncGetAttribute',C.byref(x),4,fn)
    check(x.value==meta['registers'],'loaded register count')
    c('cuOccupancyMaxActiveBlocksPerMultiprocessor',C.byref(x),fn,meta['nt'],C.c_size_t(meta['smem']))
    check(0<x.value<=12 and (meta['kind']=='fp' or x.value==1),'active blocks')
    meta['resident_ctas']=x.value
    return fn


class Case:
    def __init__(self,dev,es,host):
        xs,m=host
        self.dev=dev
        self.m=m
        ins=[d.memory(dev,es,x.nbytes,x) for x in xs]
        self.bufs=[(d.memory(dev,es,n+2*PAD),n,h) for n,h in m['outputs']]
        outs=[d.u64(q.value+PAD) for q,_,_ in self.bufs]
        if m['kind']=='k':
            self.ctrl=d.memory(dev,es,4,np.zeros(1,'u4'))
            self.args=[d.Params(*(v.value for v in ins),m['m'],m['n'],m['k'],0,0,0,outs[0].value,0,self.ctrl.value,m['lo'],m['hi'])]
        elif m['kind']=='mix':
            self.args=ins+outs+[d.u32(m['k']//32)]
        else:self.args=ins+outs+[d.u32(m['rounds'])]
        self.argv=(d.ptr*len(self.args))(*(C.addressof(x) for x in self.args))
        dev.call('cuCtxSynchronize')

    def clear(self):
        dev=self.dev
        for q,n,_ in self.bufs:
            dev.call('cuMemsetD8Async',q,0x96,C.c_size_t(n+2*PAD),dev.stream)
            dev.call('cuMemsetD8Async',d.u64(q.value+PAD),0xa5,C.c_size_t(n),dev.stream)
        dev.call('cuStreamSynchronize',dev.stream)

    def verify(self,stopped=False):
        hh=[]
        for q,n,h in self.bufs:
            x=np.empty(n+2*PAD,np.uint8)
            self.dev.call('cuMemcpyDtoH_v2',d.ptr(x.ctypes.data),q,C.c_size_t(x.nbytes))
            check(np.all(x[:PAD]==0x96) and np.all(x[-PAD:]==0x96),'canary')
            if stopped:check(np.all(x[PAD:-PAD]==0xa5),'stop word')
            hh.append(sha(x[PAD:-PAD]))
        return hh

    def batch(self,fn,meta,n):
        v=self.dev;c=v.call
        x,y=self.m['grid']
        c('cuEventRecord',v.start,v.stream)
        for _ in range(n):c('cuLaunchKernel',fn,x,y,1,meta['nt'],1,1,meta['smem'],v.stream,self.argv,None)
        c('cuEventRecord',v.end,v.stream)
        c('cuEventSynchronize',v.end)
        ms=C.c_float()
        c('cuEventElapsedTime',C.byref(ms),v.start,v.end)
        check(0<ms.value<770,'launch duration')
        return round(ms.value*1e6)


def window(tag,bins,case,meter,fn):
    meta=bins[tag][1]
    kind=meta['kind'];depth=DEPTH[kind]
    case.clear()
    case.batch(fn,meta,depth)
    case.clear()
    snaps=[]
    t0,e0,err0=energy(meter)
    for i in range(REPEAT[kind]):
        ns=case.batch(fn,meta,depth)
        snap=meter.sample()
        snaps.append([ns,clock()-t0,snap])
    t1,e1,err1=energy(meter)
    check(t1>t0 and e1>e0,'energy or timer')
    got=case.verify()
    check(got==[h for n,h in case.m['outputs']],'post-window output '+tag)
    return dict(launches=depth*REPEAT[kind],wall_ns=t1-t0,energy_mJ=e1-e0,
        endpoint_call_ns=[err0,err1],samples=snaps,checked=got)


def run(args,bins,hosts):
    result=dict(schema=32,sm=SM,limit=LIMIT,images={tag:m for tag,(_,m) in bins.items()},
                inputs={k+str(j):v[1] for (k,j),v in hosts.items()},controls=[],rows=[],
                rejected=[],full_miner=False,continuous=False)
    with ExitStack() as es:
        dev,meter,base=issue.enter(es,args)
        device_free()
        result.update(base)
        funcs={t:load(dev,es,c,m) for t,(c,m) in bins.items()}
        energy(meter)
        valid=set(funcs)
        started=clock()
        for j in range(len(SEEDS)):
            for kind in dict.fromkeys(x[1] for x in schedule() if x[0]==j):
                issue.guard()
                with ExitStack() as frame:
                    case=Case(dev,frame,hosts[kind,j])
                    for tag in KINDS[kind]:
                        if tag not in valid:continue
                        meta=bins[tag][1]
                        if kind=='k' and j==0:
                            dev.call('cuMemsetD8Async',case.ctrl,1,C.c_size_t(4),dev.stream)
                            case.clear()
                            case.batch(funcs[tag],meta,1)
                            case.verify(stopped=True)
                            dev.call('cuMemsetD8Async',case.ctrl,0,C.c_size_t(4),dev.stream)
                        case.clear()
                        ns=case.batch(funcs[tag],meta,1)
                        got=case.verify()
                        ok=got==[h for n,h in case.m['outputs']]
                        result['controls'].append(dict(j=j,tag=tag,ns=ns,got=got,ok=ok,stop_checked=kind=='k' and j==0))
                        if not ok:
                            print('NUMERIC REJECT',j,tag,flush=True)
                            valid.remove(tag)
                            result['rejected'].append(tag)
                    print('Checked',j,kind,sorted(valid.intersection(KINDS[kind])),flush=True)
                    if len(valid.intersection(KINDS[kind]))<2:continue
                    for j2,f,flip,tag in schedule():
                        if j2!=j or f!=kind or tag not in valid:continue
                        check(clock()-started<370*10**9,'wall budget')
                        issue.guard()
                        meter.sample()
                        row=window(tag,bins,case,meter,funcs[tag])
                        row.update(j=j,tag=tag,flip=flip,kind=kind,cubin=bins[tag][1]['cubin_sha256'])
                        result['rows'].append(row)
                        rate=case.m['ops']*row['launches']/row['wall_ns']/1000
                        print(j,flip,tag,round(rate,2),round(row['energy_mJ']*1e6/row['wall_ns'],2),'W',flush=True)
                    device_free()
        result['session_ns']=clock()-started
        result['last']=meter.sample()
        device_free()
    r.write_new(args.device,result)
    print('SAVED',len(result['rows']),result['rejected'],flush=True)


if __name__=='__main__':
    standby='--standby' in sys.argv
    if standby:sys.argv.remove('--standby')
    args=r.parse(__doc__)
    bins=compile_all(args)
    hosts={(k,j):make(k,j) for k in KINDS for j in range(len(SEEDS))}
    print('PREPARED',len(hosts),'CPU fixtures',flush=True)
    if args.device:
        if standby:
            until=clock()+180*10**9
            while True:
                try:issue.guard();break
                except ValueError as ex:
                    if str(ex)!='competing load' or clock()>=until:raise
                    time.sleep(.5)
        run(args,bins,hosts)
