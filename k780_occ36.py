"""Optional one-pass q16 counter diagnostic after the matched trial. No miner or power control.
Run with the isolated standard library. --check validates host metrics without launching a kernel.
"""
import argparse,ctypes as c,gzip,hashlib,json,math,os,random,time,sys
from pathlib import Path
from contextlib import ExitStack
ROOT=Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
source=ROOT/'k780_range_named.py'
if sha(source.read_bytes().replace(b'\r\n',b'\n'))!='8114be9368ffa02a3eec990de07f2891dfd7638478791ba6655c7a1bf9c1a660':
    raise RuntimeError('range library identity')
sys.path.insert(0,str(ROOT))
import k780_range_named as h
sys.path.pop(0)
require=h.need
require(Path(h.__file__).resolve()==source,'library path')
CUBIN='dd7f9f71855a8af4c4a69d1bffc93e1f59c3b04757cafd5e6875e573bfa25f2f'
METRICS=h.common+['smsp__warps_active.sum',h.tensor,'sm__issue_active.sum','smsp__warps_eligible.sum']
P,U,J,ref=h.P,h.U,h.J,h.ref
def inputs(expected):
    root=ROOT.parent/'q36-profile-inputs'
    b=(root/'spec.json').read_bytes()
    require(sha(b)==expected,'unexpected manifest')
    spec=json.loads(b)
    require(spec['cubin']==CUBIN and len(spec['bindings'])==2,'q16 manifest')
    files={'q16.cubin':CUBIN}
    for i,item in enumerate(spec['bindings']):
        require(item['grid']==[510,1,1] and item['threads']==128 and
                item['rounds']==[1,32768][i] and item['bytes']==[12533760,18360,16711680],'q16 layout')
        files[str(i)+'panel.bin'],files[str(i)+'descriptor.bin']=item['inputs']
    data=h.verified(root,files)
    for i,item in enumerate(spec['bindings']):
        require([len(data[str(i)+k+'.bin']) for k in ('panel','descriptor')]==item['bytes'][:2],'sizes')
    return spec,data

def measure(api,spec,data):
    with ExitStack() as es:
        nv=h.meter(es)
        lib=c.WinDLL(str(h.SYS/'nvcuda.dll'))
        def cu(fn,*args):h.check(lib,fn,*args)
        cu('cuInit',0)
        x=h.I()
        cu('cuDeviceGetCount',ref(x))
        require(x.value==1,'one card')
        for k,v in ((16,170),(75,12),(76,0),(10,32),(39,1536)):
            cu('cuDeviceGetAttribute',ref(x),k,0)
            require(x.value==v,'card attributes')
        api('ProfilerInitialize',h.param(h.Empty))
        es.callback(api,'ProfilerDeInitialize',h.param(h.Empty))
        ctx=P()
        cu('cuDevicePrimaryCtxRetain',ref(ctx),0)
        es.callback(cu,'cuDevicePrimaryCtxRelease_v2',0)
        cu('cuCtxSetCurrent',ctx)
        es.callback(cu,'cuCtxSetCurrent',P())
        length=api('ProfilerGetCounterAvailability',h.param(h.Availability,ctx)).f1
        image=h.buf(length)
        api('ProfilerGetCounterAvailability',h.param(h.Availability,ctx,length,h.ptr(image)))
        with ExitStack() as st:h.configure(api,st,h.ptr(image),METRICS)
        print('READY. Waiting for independent idle window.',flush=True)
        idle=0
        for i in range(180):
            time.sleep(1)
            s=nv()
            idle=idle+1 if s['util']<25 and s['W']<170 else 0
            if idle>=6:break
        require(idle>=6,'no idle window')
        # Only the pinned, unmodified q16 binary. No parallel screen.
        mod,fn,stream=P(),P(),P()
        cu('cuModuleLoadData',ref(mod),h.S(data['q16.cubin']))
        es.callback(cu,'cuModuleUnload',mod)
        cu('cuModuleGetFunction',ref(fn),mod,b'orbit')
        cu('cuFuncGetAttribute',ref(x),4,fn)
        require(x.value==160,'registers')
        cu('cuStreamCreate',ref(stream),1)
        es.callback(cu,'cuStreamDestroy_v2',stream)
        def alloc(n,b=None):
            v=U()
            cu('cuMemAlloc_v2',ref(v),U(n))
            es.callback(cu,'cuMemFree_v2',v)
            if b is not None:cu('cuMemcpyHtoD_v2',v,h.S(b),U(n))
            return v
        pad=16384
        nbytes=16711680+2*pad
        buf=alloc(nbytes)
        out=h.buf(nbytes)
        def upload(b):return alloc(len(b),b)
        cases=[[upload(data[str(i)+k+'.bin']) for k in ('panel','descriptor')]+
               [U(buf.value+pad),J(n)] for i,n in enumerate((1,32768))]
        checks=[]
        def run(tag,grid,warps,before=None,after=None):
            i=int(tag=='q16')
            require(grid==510 and warps==4,'grid')
            argv=(P*4)(*(c.addressof(v) for v in cases[i]))
            cu('cuMemsetD8Async',buf,0x96,U(nbytes),stream)
            cu('cuStreamSynchronize',stream)
            if before:before()
            a=time.perf_counter_ns()
            cu('cuLaunchKernel',fn,grid,1,1,128,1,1,0,stream,argv,P())
            cu('cuStreamSynchronize',stream)
            b=time.perf_counter_ns()
            if after:after()
            cu('cuMemcpyDtoH_v2',out,buf,U(nbytes))
            raw=out.raw
            require(raw[:pad]==raw[-pad:]==bytes([0x96])*pad,'guard')
            result=sha(raw[pad:-pad])
            require(result==spec['bindings'][i]['output'],'readback')
            checks.append(result)
            return (b-a)/1e6
        run('layout',510,4)
        run('q16',510,4)
        record=h.capture(api,ctx,image,METRICS,[('q16',510,4)]*3,run,lambda:None,True)
        require(len(record['raw'])==3 and record['dropped']==0,'ranges')
        result=[]
        for i,x in enumerate(record['raw']):
            require(x['name']==record['planned'][i] and 'counters' in x,'range identity')
            elapsed,active,warps,tc,issue,eligible=x['counters']
            require(0<active<=elapsed and 0<warps<=48*active,'activity')
            result.append(dict(active_warps_per_active_sm=warps/active,
                         achieved_occupancy=warps/(active*48),elapsed_occupancy=warps/(elapsed*48),
                         raw_qmma_per_elapsed_sm_cycle=4278190080/elapsed))
        return dict(cubin=CUBIN,readbacks=checks,seed=spec['seed'],raw=record,derived=result,scored=False)

def main():
    p=argparse.ArgumentParser()
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--device',metavar='INPUT_MANIFEST_SHA256')
    args=p.parse_args()
    dll=ROOT.parent/'cadence-tools'/'13.3.35'
    require({f.name for f in dll.glob('*.dll')}==set(h.DLL),'dll set')
    h.verified(dll,h.DLL)
    with os.add_dll_directory(str(dll)):
        library=c.WinDLL(str(dll/'cupti64_2026.2.0.dll'))
        api=h.setup_api(library)
        with ExitStack() as st:
            h.configure(api,st,None,METRICS)
            print('Host configuration, one pass',METRICS)
        if args.check:return
        spec,data=inputs(args.device)
        dest=ROOT/'r36'/'occupancy.json'
        stop=json.loads(gzip.decompress((ROOT/'r36'/'raw'/'end.json.gz').read_bytes()))
        require(not dest.exists() and stop.get('all_done') is True,'complete capture required')
        result=measure(api,spec,data)
        with dest.open('x',encoding='ascii',newline='\n') as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write('\n')
        print('DONE')
if __name__=='__main__':main()
