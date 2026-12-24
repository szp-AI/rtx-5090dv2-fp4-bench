"""Synthetic K780 tracing, operand and code-generation controls. No real jobs.
Only the pinned, isolated stage output is computed. No clock or miner control.
"""
import os,gzip,json,ctypes as C,random,itertools,statistics as st
from pathlib import Path
from contextlib import ExitStack
import numpy as np
import k780_device as d
from k780_fixed import executable,check,verify_guards,series,byrate,balanced,digest,SPLIT
from k780_cpu_full import full
import re,argparse

def trace(code,p):
    # Only host-created matrices whose K is a multiple of p*128 are used.
    assert p in (16,32)
    first='    grp.template operator()<true, false>'
    main='    for (int s = 4; s < S - 4; s += 4) grp.template operator()<false, true>(std::make_integer_sequence<int, 4>{}, s, 1);'
    last='    grp.template operator()<false, false>(std::make_integer_sequence<int, 4>{}, S - 4, 2);'
    for key in (first,main,last):check(code.count(key)==1,'source location')
    record="""    auto record = [&](int segment){
      __syncthreads();
      if (threadIdx.x==0) {
        unsigned long long now;
        unsigned cyc,smid;
        asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(now) :: "memory");
        asm volatile("mov.u32 %0, %%clock;" : "=r"(cyc));
        asm volatile("mov.u32 %0, %%smid;" : "=r"(smid));
        unsigned *slot = p.count + (tile*(S/STRIDE+1)+segment)*4;
        asm volatile("st.global.v4.u32 [%0], {%1,%2,%3,%4};" :: "l"(slot),"r"(unsigned(now)),"r"(unsigned(now>>32)),"r"(cyc),"r"(smid) : "memory");
      }
      __syncthreads();
    };
    record(0);
"""
    return (code.replace(first,record+first).replace(main,main.replace(') grp.',') { grp.')+
        '\n      if (((s+4) % STRIDE)==0) record((s+4)/STRIDE);\n    }')
        .replace(last,last+'\n    record(S/STRIDE);').replace('STRIDE',str(p*4)))

def build_one(lib,code,nt,sh,no_cache=False):
    meta={}
    cub,log=d.base.compile_only(lib,code,'-O1',record=meta,preserve_device_flags=not no_cache)
    text,n=executable(cub)
    get=lambda x:int(re.search(r'(\d+) '+x,log)[1])
    return cub,dict(compile_audit=meta,nt=nt,smem=sh,regs=get('registers'),stores=get('bytes spill stores'),
                   loads=get('bytes spill loads'),code_sha256=digest(code.encode()),text_sha256=text,text_bytes=n)

def build(lib,src):
    code,nt,sh=d.render(src,'upstream',None)
    obj={}
    for m in ['upstream','PL30','PL33']:
        obj[m]=build_one(lib,*d.render(src,m,None))
    for tag in ['s8.u8','u8.s8','s8.s8','u8.u8.satfinite']:
        new='s32.'+tag+'.s32' if not tag.endswith('satfinite') else 'satfinite.s32.u8.u8.s32'
        body=code.replace('s32.u8.u8.s32',new)
        check(body!=code,'MMAs')
        obj[tag]=build_one(lib,body,nt,sh)
    for p in (16,32):obj['watch'+str(p)]=build_one(lib,trace(code,p),nt,sh)
    return obj

def variants(lib,src,count):
    spec=dict(d.configs(True))[SPLIT]
    old=json.loads(Path(__file__).with_name('k780_idle_fixed.json').read_text('ascii'))
    tags={'4dbf176952e3':'318','2305fc9af4c5':'414','8426cdff84c0':'434'}
    history=[]
    obj={}
    for j in range(count):
        cub,s=build_one(lib,*d.render(src,SPLIT,spec),no_cache=True)
        key=s['text_sha256'][:12]
        history.append([s['compile_audit']['ptx_sha256'],s['compile_audit']['cubin_sha256'],s['text_sha256'],s['regs']])
        if key in tags:
            prior=old['profiles'][SPLIT+'_'+key]
            check(s['regs']==126 and s['text_sha256']==prior['text_sha256'] and
                 s['compile_audit']['cubin_sha256']==prior['module_input_sha256'],'split binary')
            obj['slots'+tags[key]]=cub,s
        if len(obj)==len(tags):break
    return obj,history

def attach(dev,sub,data):
    # Worst case, 32 intervals + 1 endpoint, 16 bytes per record.
    n=data.tiles*(data.k//2048+1)*4
    buf=np.empty(n+8192,np.uint32)
    raw=d.memory(dev,sub,buf.nbytes)
    data.p.count=raw.value+16384
    def reset():dev.call('cuMemsetD8Async',raw,0x97,C.c_size_t(buf.nbytes),dev.stream)
    def read(p):
        dev.call('cuMemcpyDtoH_v2',d.ptr(buf.ctypes.data),raw,C.c_size_t(buf.nbytes))
        end=4096+data.tiles*(data.k//(128*p)+1)*4
        check(np.all(buf[:4096]==0x97979797) and np.all(buf[end:]==0x97979797),'trace guard')
        rawrows=buf[4096:end].reshape(data.tiles,-1,4).astype(np.uint64)
        ns=(rawrows[:,:,0]+(rawrows[:,:,1]<<32)).astype(np.int64)
        cyc=rawrows[:,:,2].astype(np.int64)
        sm=rawrows[:,:,3].astype(np.int32)
        check(np.all(np.diff(ns,axis=1)>0) and np.all(sm!=0x97979797),'valid timestamps')
        delta=np.diff(cyc,axis=1)%2**32
        check(np.all(delta>0),'clock')
        return dict(start=(ns[:,0]-ns.min()).tolist(),ns=np.diff(ns,axis=1).tolist(),
                    ticks=delta.tolist(),sm=sm[:,0].tolist(),moves=int(np.count_nonzero(np.diff(sm,axis=1))))
    return reset,read

def validate(dev,meter,loops):
    checks={}
    for k in (8192,16384,32768,65536):
        with ExitStack() as sub:
            data=d.Data(dev,sub,4,k,780+k)
            reset,read=attach(dev,sub,data)
            verify=verify_guards(dev,sub,data)
            for corr in (0,1):
                expected=full(k,bool(corr))
                dev.call('cuMemsetD8_v2',d.u64(data.p.corr),corr,C.c_size_t(64))
                for tag,loop in loops.items():
                    data.clear()
                    reset()
                    loop.run(data)
                    got=data.read()
                    check(np.array_equal(got,expected),('CPU mismatch',k,corr,tag,np.count_nonzero(got!=expected)))
                    verify(expected)
                    if tag.startswith('watch'):read(int(tag[5:]))
                checks[f'{k}_{corr}']=digest(expected)
                meter.sample()
            print('all checks passed',k,len(loops),flush=True)
    return checks

def profile(dev,meter,loops,warm=False):
    rows=[]
    with ExitStack() as sub:
        data=d.Data(dev,sub,1360 if warm else 680,65536,81131,'greedy')
        reset,read=attach(dev,sub,data)
        verify=verify_guards(dev,sub,data)
        data.clear()
        loops['upstream'].run(data)
        expected=verify().copy()
        history=[]
        if warm:
            for _ in range(60):
                loops['upstream'].run(data,5)
                history.append(meter.sample())
            verify(expected)
        order=list(itertools.permutations(['upstream','watch16','watch32']))
        random.Random(701).shuffle(order)
        for rep,seq in enumerate(order):
            for tag in seq:
                reset()
                data.clear()
                ms=loops[tag].run(data)
                verify(expected)
                line=dict(rep=rep,name=tag,event_ms=ms,**meter.sample())
                if tag!='upstream':line.update(read(int(tag[5:])))
                rows.append(line)
        record=dict(rows=rows,tiles=data.tiles,k=data.k,ops=data.ops,trace=digest(expected))
        if warm:record['warmup']=history
        return record

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('source',type=Path)
    a.add_argument('nvrtc',type=Path)
    a.add_argument('output',type=Path)
    a.add_argument('--device',action='store_true')
    a.add_argument('--tries',type=int,default=120)
    a.add_argument('--quick',action='store_true')
    a.add_argument('--warm',action='store_true')
    p=a.parse_args()
    check(not p.output.exists() and 0<=p.tries<=200,'parameters')
    dll=p.nvrtc.resolve(strict=True)
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ['PATH']
    src=d.upstream(p.source)
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        obj=build(lib,src)
        others,history=variants(lib,src,p.tries)
        obj.update(others)
    out=dict(profiles={tag:s for tag,(cub,s) in obj.items()},builds=history,
             nvrtc=digest(dll.read_bytes()),upstream=d.base.UPSTREAM)
    print('images',[(tag,s['regs'],s['stores']) for tag,(cub,s) in obj.items()],len(history),flush=True)
    if p.device:
        info=d.gpu()
        with ExitStack() as es:
            dev=d.Device(es)
            check(dev.nsm==170,'170 SM')
            meter=d.Meter(es)
            out.update(gpu=info['gpu'],driver=info['driver'],SMs=dev.nsm,pre=d.wait_idle(meter,16))
            loops={tag:d.Loop(dev,es,cub,s) for tag,(cub,s) in obj.items()}
            out['verify']=validate(dev,meter,loops)
            out['watch']=profile(dev,meter,loops,p.warm)
            if not p.quick:
                groups=[['upstream','PL30','PL33'],['upstream','s8.u8','u8.s8','s8.s8','u8.u8.satfinite']]
                if len(others)==3:groups.append(sorted(others))
                out.update(groups=groups,tests=[])
                rng=random.Random(80531)
                for seed in [81701,81707,81713,81721,81727,81737]:
                    with ExitStack() as sub:
                        data=d.Data(dev,sub,1360,65536,seed,'greedy')
                        verify=verify_guards(dev,sub,data)
                        for names in groups:
                            orders=balanced(rng,names)
                            r=series(loops,data,verify,meter,names,orders,3)
                            print(seed,byrate(r),flush=True)
                            out['tests'].append(dict(seed=seed,**r))
            out['final']=meter.sample()
    with p.output.open('xb') as f:f.write(gzip.compress(json.dumps(out,separators=(',',':')).encode(),mtime=0))
if __name__=='__main__':main()
