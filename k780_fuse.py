"""Fuse two K780 preparation steps and compare equal work on synthetic data.
CPU builds only unless --device is explicitly provided. Does not touch a miner.
The optional --patch is a source diff for a clean checkout of the pinned revision.
"""
from k780_prep import (d,m,C,Path,np,check,os,ExitStack,gzip,json,digest,argparse,
                      verify_guards,random,prepare,ROOT,read,kernels,pack,K,SIZE)
from k780_scope import build_one
import difflib
from itertools import permutations

INPUTS=(950011,950021,950029,950039,950041,950047,950057,950063)
SEED=951503


def transform(src):
    check(digest(src.encode())==d.base.SOURCE_SHA256,'wrong source')
    lane=(ROOT/'k780_reorder.cuh').read_text('utf8')
    check(digest(lane.encode())=='ab98db15a865467c09d4ed1215b51c7a3270e53273b3eb5969ff2c3e0c9d276a','lane version')
    body=lane[:lane.index('// Drop-in body')].replace(' Keep maxnib() from that file.','')+lane[lane.index('__global__'):]
    # Use only the no-exchange version. Keep the exact upstream order.
    body=body[:body.index('    // Optional:')]+body[body.index('#endif',body.index('    // Optional:'))+7:]
    check(body.count('const Pair v = g[c];')==1 and 'K780_EXCHANGES' not in body,'fused source')
    body=body.replace('void reorder_pairs(Pair *pairs, int k)',
            'void prepare_fused(const uint32_t *ia, const uint32_t *ib, Pair *pairs, int k)')
    body=body.replace('const Pair v = g[c];','const int i = blk * 128 + c;\n    const Pair v = make_uint2(ia[i], ib[i]);')
    a=src.index('__global__ void build_pairs(')
    b=src.index('__device__ __forceinline__ unsigned maxnib(',a)
    c=src.index('} // namespace K780_NS',b)
    # The isolated source has a single prepare_pairs call path for the two arrays.
    updated=src[:a]+src[src.index('// Bank-conflict-aware',a):b]+body+src[c:]
    a=updated.index('  build_pairs<<<')
    b=updated.index('  return cudaGetLastError();',a)
    updated=updated[:a]+'''  if (k <= 0 || k % 128) return cudaErrorInvalidValue;
  prepare_fused<<<(k / 128 + 3) / 4, 128, 0, s>>>((const uint32_t *)ia, (const uint32_t *)ib, pairs, k);
'''+updated[b:]
    check(updated.count('prepare_fused')==2 and 'maxnib(' not in updated and
          'reorder_pairs' not in updated and 'build_pairs' not in updated,'call path')
    return updated,body


def build(src,dll,inputs,patch):
    orig=d.upstream(src)
    updated,fused=transform(orig)
    if patch:
        diff=''.join(difflib.unified_diff(orig.splitlines(True),updated.splitlines(True),
             'a/kernels/kernel780.cu','b/kernels/kernel780.cu'))
        with patch.open('x',encoding='utf8',newline='\n') as f:f.write(diff.replace('\n \n','\n\n'))
    prefix,images=prepare(src,dll,inputs)
    library=kernels(src,dll)
    buildcode=orig[orig.index('__global__ void build_pairs('):orig.index('// Bank-conflict-aware')]
    header='using uint32_t=unsigned; using uint8_t=unsigned char; using Pair=uint2;\n'
    with os.add_dll_directory(str(dll.resolve().parent)):
        lib=C.CDLL(str(dll.resolve()))
        for key,body,nt in [('build_pairs',buildcode,256),('prepare_fused',fused,128)]:
            code=header+body.replace('__global__','extern "C" __global__').replace('void '+key+'(','void probe(')
            check(code.count('void probe(')==1,'entry')
            meta={}
            cub,_=d.base.compile_only(lib,code,'-O3',record=meta)
            check(digest(cub)==meta['cubin_sha256'],'compile')
            library[key]=(cub,nt,meta)
    return images['upstream'],{k:library[k] for k in ('original','lane128','build_pairs','prepare_fused')},digest(updated.encode())


def experiment(dev,stack,meter,stage,library):
    c=dev.call
    rng=random.Random(SEED)
    funcs={k:dev.jit(stack,v[0]) for k,v in library.items()}
    jobs=[]
    references=[]
    # Allocate once. No alias with ia/ib. The current matrix depends on its own pairs.
    for seed in INPUTS:
        data=d.Data(dev,stack,1360,K,seed,'random')
        source=pack(data.offsets)
        data.offsets=d.reorder(data.offsets)
        expected=pack(data.offsets)
        ref=d.memory(dev,stack,SIZE,expected)
        va,vb=[d.memory(dev,stack,SIZE//2,np.ascontiguousarray(x)) for x in source.T]
        dst=d.memory(dev,stack,SIZE+32768)
        c('cuMemsetD8_v2',dst,0x6d,C.c_size_t(SIZE+32768))
        pairs=d.u64(dst.value+16384)
        args=[va,vb,pairs,d.i32(K)]
        ptrs=[C.addressof(x) for x in args]
        big=(d.ptr*4)(*ptrs)
        small=(d.ptr*2)(*ptrs[2:])
        verify=verify_guards(dev,stack,data)
        data.p.pairs=ref.value
        data.clear()
        stage.run(data)
        trace=verify().copy()
        data.p.pairs=pairs.value
        jobs.append((data,verify,trace,expected,args,big,small,dst,ref))
        references.append(dict(seed=seed,src=digest(source),pairs=digest(expected),trace=digest(trace)))
        meter.sample()
    host=np.empty((K,2),np.uint32)
    guard=np.empty(16384,np.uint8)

    def launch(func,blocks,nt,args,sh=0):
        c('cuLaunchKernel',func,blocks,1,1,nt,1,1,sh,dev.stream,args,None)

    def prep(j,mode):
        big,small=jobs[j][5:7]
        if mode=='fused':launch(funcs['prepare_fused'],128,128,big)
        else:
            launch(funcs['build_pairs'],256,256,big)
            launch(funcs[mode],128,128,small)

    def matrix(j):launch(stage.func,170,256,jobs[j][0].argv,stage.sh)

    def run(tag,order,combined):
        mode,layout=tag.split('/')
        for data,_,_,_,args,*_ in jobs:
            c('cuMemsetD8Async',args[2],0xa5,C.c_size_t(SIZE),dev.stream)
            if combined:data.clear()
        # Prequeue behind the same independent unmeasured K780 stage using reference pairs.
        first=jobs[order[0]]
        first[0].p.pairs=first[8].value
        matrix(order[0])
        first[0].p.pairs=first[4][2].value
        first[0].clear()
        c('cuEventRecord',dev.start,dev.stream)
        for _ in range(1 if combined else 4):
            for j in order:
                prep(j,mode)
                if combined and layout=='each':matrix(j)
            if combined and layout=='batch':
                for j in order:matrix(j)
        c('cuEventRecord',dev.end,dev.stream)
        c('cuEventSynchronize',dev.end)
        ms=C.c_float()
        c('cuEventElapsedTime',d.ref(ms),dev.start,dev.end)
        check(0<ms.value<550,'event')
        point=meter.sample()
        for data,verify,trace,expected,args,_,_,dst,_ in jobs:
            c('cuMemcpyDtoH_v2',d.ptr(host.ctypes.data),args[2],C.c_size_t(SIZE))
            check(np.array_equal(host,expected),'pair mismatch')
            for addr in [dst.value,dst.value+16384+SIZE]:
                c('cuMemcpyDtoH_v2',d.ptr(guard.ctypes.data),d.u64(addr),C.c_size_t(16384))
                check((guard==0x6d).all(),'guard')
            if combined:verify(trace)
        return dict(tag=tag,ms=ms.value,n=8 if combined else 32,**point)

    out=dict(references=references,rows=[])
    for combined,group in [(False,['original/each','lane128/each','fused/each']),
                           (True,['original/each','original/batch','fused/each','fused/batch'])]:
        orders=list(permutations(group))
        rng.shuffle(orders)
        tasks=list(range(8))
        rng.shuffle(tasks)
        for rep,order in enumerate(orders):
            seq=tasks[rep%8:]+tasks[:rep%8]
            for tag in order:
                out['rows'].append(dict(combined=combined,rep=rep,seq=seq,**run(tag,seq,combined)))
            if rep%6==5:print('completed',combined,rep+1,flush=True)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('inputs',type=Path)
    p.add_argument('--patch',type=Path)
    p.add_argument('--device',type=Path)
    a=p.parse_args()
    baseline,library,patched=build(a.source,a.nvrtc,a.inputs,a.patch)
    print('verified builds',patched,flush=True)
    if not a.device:return
    check(not a.device.exists(),'fresh file')
    info=d.gpu()
    check(info['gpu']=='NVIDIA GeForce RTX 5090 D v2','model')
    out=dict(gpu=info['gpu'],driver=info['driver'],profiles={k:v[2] for k,v in library.items()},
             plan=digest((ROOT/'k780_fuse_plan.txt').read_bytes().replace(b'\r\n',b'\n')),
             patched=patched,image=digest(baseline[0]))
    with ExitStack() as stack:
        meter=d.Meter(stack)
        out['idle']=d.wait_idle(meter,150)
        dev=d.Device(stack)
        check(dev.nsm==170,'device')
        stage=d.Loop(dev,stack,*baseline)
        check(stage.blocks==170,'grid')
        out.update(experiment(dev,stack,meter,stage,library))
        out['last']=meter.sample()
    with a.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(out,separators=(',',':'),allow_nan=False).encode(),mtime=0))
    print('FUSION DONE',flush=True)


if __name__=='__main__':main()
