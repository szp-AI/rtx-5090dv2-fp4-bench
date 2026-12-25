"""Matched 2x2x2 transfer, load and layout ablation. Same host products and folds as tile25."""
from contextlib import ExitStack
import ctypes as C
import os,random,re,time,tempfile
import k780_tile25 as t
from k780_tile25 import s,issue,r,d,check,digest,N,guard

SEEDS=(253007,253031,253049,253073)
TAGS=('grid0',)+tuple(f'{i:03b}' for i in range(8))+('ring3','ring4')
REPEAT=56
OPS=t.OPS


def generate(tag):
    if tag=='grid0':return t.source('grid0'),0
    depth=int(tag[-1]) if tag.startswith('ring') else 2
    async_copy,grouped,rot=(1,1,1) if depth>2 else map(int,tag)
    q=t.source('x0' if rot else 'a0')
    if not grouped:
        # Keep identical matrix coordinates, only use scalar shared reads.
        block=s.MMA.replace('2+(i<N-10)','0')
        block=re.sub(r'rd\(([ab])\+([^)]*)\)',r'rd(\1+sw(\2))',block)
        a=q.index('        U bv4[4][4];')
        b=q.index('        if((k&3)==3)')
        q=q[:a]+'        #pragma unroll\n        for(int i=0;i<5;i++){\n'+block+'\n        }\n'+q[b:]
    if not async_copy:
        i=q.index('    int t=threadIdx.x;',q.index('void copy('))
        j=q.index('\n}',i)
        q=q[:i]+'''    int t=threadIdx.x;
    #pragma unroll
    for(int z=0;z<13;z++)dst[sw(t+256*z)]=z<5?a[t+256*z]:b[t+256*(z-5)];'''+q[j:]
        q=q.replace('asm volatile("cp.async.wait_group 0;":::"memory");','')
    if depth>2:
        q=q.replace('__shared__ U stage[2][416*8];','extern __shared__ U stage[][416*8];')
        q=q.replace('copy(stage[0],left,right);','\n    '.join(
            f'copy(stage[{i}],left+{i}*1280,right+{i}*2048);' for i in range(depth-1)))
        wait='asm volatile("cp.async.wait_group 0;":::"memory");'
        step=f'asm volatile("cp.async.wait_group {depth-2};":::"memory");'
        check(q.count(wait)==2,'wait anchors')
        q=q.replace(wait,step,1).replace(wait,f'if(k+{depth-1}<steps) {step} else {wait}')
        q=q.replace('if(k+1<steps) copy(stage[(k+1)&1],left+(k+1)*1280,right+(k+1)*2048);',
            f'if(k+{depth-1}<steps) copy(stage[(k+{depth-1})%{depth}],left+(k+{depth-1})*1280,right+(k+{depth-1})*2048);')
        q=q.replace('a=stage[k&1]','a=stage[k%'+str(depth)+']')
    return q,depth*13312 if depth>2 else 0


def build(lib,args,tmp):
    bins={}
    for tag in TAGS:
        code,sh=generate(tag)
        rec={}
        cub,log=d.base.compile_only(lib,code,'-O3',record=rec)
        lines=issue.sass(args,cub,tmp)
        counts={k:sum(bool(re.search(r'\b'+k+r'\b',l)) for l in lines)
                for k in ['IMMA','LDGSTS','LDSM','LDL','STL','LDG','LDS']}
        regs=int(re.search(r'Used (\d+) registers',log)[1])
        static=int(re.search(r'(\d+) bytes smem',log)[1])
        print(tag,regs,static,sh,counts,flush=True)
        check('0 bytes spill stores, 0 bytes spill loads' in log and static==(16384 if sh else 43008),'storage')
        if tag.isdigit():
            check(bool(counts['LDGSTS'])==bool(int(tag[0])) and bool(counts['LDSM'])==bool(int(tag[1])),'factor')
        bins[tag]=cub,dict(audit=rec,regs=regs,sh=sh,static=static,sites=counts)
    return bins


def module(dev,es,cub,stat):
    if not stat['sh']:return s.module(dev,es,cub,stat)
    check(digest(cub)==stat['audit']['cubin_sha256'],'image')
    mod,func=d.ptr(),d.ptr()
    buf=C.create_string_buffer(cub)
    c=dev.call
    c('cuModuleLoadData',d.ref(mod),buf)
    es.callback(c,'cuModuleUnload',mod)
    c('cuModuleGetFunction',d.ref(func),mod,b'interleave23')
    c('cuFuncSetAttribute',func,8,stat['sh'])
    x=C.c_int()
    for attr,expect in ((1,stat['static']),(4,stat['regs'])):
        c('cuFuncGetAttribute',d.ref(x),attr,func)
        check(x.value==expect,'attributes')
    c('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(x),func,256,C.c_size_t(stat['sh']))
    check(x.value==1,'CTA count')
    return func


def collect(args,bins):
    gold={}
    for seed in SEEDS:
        gold[seed]=s.reference(*s.panels(seed))
        print('CPU ready',seed,flush=True)
    with ExitStack() as es:
        dev,meter,out=issue.enter(es,args)
        t.device_free()
        mods={k:module(dev,es,*v) for k,v in bins.items()}
        out.update(images={k:v[1] for k,v in bins.items()},rows=[],references={},ops=OPS)
        for seed in SEEDS:
            guard()
            a,b=s.panels(seed)
            values,fold=gold[seed]
            out['references'][seed]=[digest(v) for v in (a,b,values,fold)]
            with ExitStack() as ts:
                src=d.memory(dev,ts,a.nbytes+b.nbytes)
                s.upload(dev,src,a);s.upload(dev,src,b,a.nbytes)
                dev.call('cuCtxSynchronize')
                dst,tr=s.Output(dev,ts,values),s.Output(dev,ts,fold)
                steps=d.u32(s.STEPS)
                vec=(d.ptr*4)(*(C.addressof(v) for v in (src,dst.ptr,tr.ptr,steps)))
                def test(tag,n):
                    dst.clear();tr.clear()
                    start=time.perf_counter_ns()
                    ms=d.interval(dev,mods[tag],N,256,bins[tag][1]['sh'],vec,n)
                    wall=time.perf_counter_ns()-start
                    met=meter.sample()
                    dst.verify();tr.verify()
                    return dict(key=tag,seed=seed,n=n,ns=round(ms*1e6),wall=wall,meter=met)
                for tag in TAGS:test(tag,1)
                print('All tags verified',seed,flush=True)
                for j,(idx,tag) in enumerate(t.order(seed,TAGS)):
                    if j%5==0:guard()
                    out['rows'].append(dict(batch=idx,**test(tag,REPEAT)))
        guard()
        t.device_free()
        r.write_new(args.device,out)


if __name__=='__main__':
    args=r.parse(__doc__)
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        bins=build(issue.tools(args),args,tmp)
    if args.device:collect(args,bins)
