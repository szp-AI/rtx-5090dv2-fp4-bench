"""RTX 5090 D v2, same binary with three operand orders. Offline unless --device.
Windows x64, NVRTC 13.2. No settings changes, mining code or network access.
"""
from pathlib import Path
from contextlib import ExitStack
import argparse, ctypes as C, gzip, hashlib, json, os, random, re, subprocess, tempfile, time
import numpy as np
import k780_device as d
from k780_device import check

SM, T, N, P, I, J = 170, 256, 16, 128, 64, 16
W = SM*T//32
ARMS = ('fixed','repeat','rotate')
TAGS = ('int8','fp4')
SEEDS = (705173, 705197)
NINST = T//32 * P * I * (2*J)
SHA = lambda b: hashlib.sha256(b).hexdigest()
ROOT = Path(__file__).resolve().parent

def inputs(tag, seed):
    """Independent host reference for each lane. A0..3 use one repeated word.
    For FP4, B uses a single value per column so location metadata cannot
    change the numerical answer. All scales equal one. No pruned zero values.
    """
    rng = np.random.default_rng(seed)
    fp = tag == 'fp4'
    def pack(v,bits):
        return (v.astype(np.uint32) << (np.arange(v.shape[-1],dtype=np.uint32)*bits)).sum(-1,dtype=np.uint32)
    if fp:
        codes = np.array([1,2,3,4,5,6,7,9,10,11,12,13,14,15],np.uint32)
        a = rng.choice(codes,(W,8,4,8))
        b = rng.choice(codes,(W,8,1))
        vals = np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],np.int32)
        # Each of 32 A values appears twice. Both operands in half-units.
        one = vals[a].sum((2,3))[:,:,None]*vals[b].transpose(0,2,1)*0.5
        av = pack(a,4).reshape(W,32)
        bv = np.repeat(b,4,axis=1).reshape(W,32)*np.uint32(0x11111111)
        fa,fb,fx = 0x22222222,0x22222222,64
    else:
        a,b = rng.integers(0,128,(2,W,8,4,4),dtype=np.uint32)
        aa,bb = (v.reshape(W,8,16).astype(np.int64) for v in (a,b))
        one = 2*(aa @ bb.transpose(0,2,1))
        av,bv = (pack(v,8).reshape(W,32) for v in (a,b))
        fa,fb = 0x17131d0d,0x14191b17
        fx = 8*sum(x*y for x,y in zip(fa.to_bytes(4,'little'),fb.to_bytes(4,'little')))
    want = (one * (2*I)).reshape(W,32,2).astype(np.float32 if fp else np.int32)
    base = np.stack((av,bv,want[:,:,0].copy().view(np.uint32),want[:,:,1].copy().view(np.uint32)),1)
    const = np.array([fa,fb,np.float32(fx*2*I).view(np.uint32) if fp else fx*2*I,
                      np.float32(fx*2*I).view(np.uint32) if fp else fx*2*I],np.uint32)
    w = np.arange(W)[:,None]
    idx = w//J*J+(w+np.arange(J))%J
    check(np.array_equal(np.sort(idx,axis=0),np.repeat(w,J,axis=1)),'permutation')
    fixed = np.broadcast_to(const[None,None,:,None],(W,J,4,32)).copy()
    return dict(fixed=fixed,repeat=np.repeat(base[:,None],J,axis=1),rotate=base[idx])

def source(tag):
    fp = tag == 'fp4'
    kind, register, cast = ('float','f','__uint_as_float') if fp else ('int','r','int')
    ins = 'mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32'
    rhs = '{%4,%4,%4,%4},{%5,%5},{%0,%1,%2,%3}'
    extra = ''
    if fp:
        ins = 'mma.sp::ordered_metadata.sync.aligned.m16n8k128.row.col.kind::mxf4nvf4.block_scale.scale_vec::4X.f32.e2m1.e2m1.f32.ue4m3'
        rhs = '{%4,%4,%4,%4},{%5,%5,%5,%5},{%0,%1,%2,%3},%6,0,%7,{0,0},%7,{0,0}'
        extra = ',"r"(0x44444444u),"r"(0x38383838u)'
    seq = []
    for j in list(range(J))*2:
        out = ','.join(f'"+{register}"(v[{j}][{k}])' for k in range(4))
        seq.append(f'asm volatile("{ins} {{%0,%1,%2,%3}},{rhs};" : {out} : "r"(a[{j}]),"r"(b[{j}]){extra});')
    return r'''
extern "C" __global__ void probe(unsigned *count, unsigned long long *time,
                    const unsigned *__restrict__ data, unsigned corrupt) {
    int tid=blockIdx.x*blockDim.x+threadIdx.x;
    const unsigned *ptr=data+tid/32*JVAL*128+tid%32;
    unsigned a[JVAL], b[JVAL];
    TYPE ref[JVAL][2];
    #pragma unroll
    for(int j=0;j<JVAL;j++){
        a[j]=ptr[j*128]; b[j]=ptr[j*128+32];
        ref[j][0]=CAST(ptr[j*128+64]) + TYPE(corrupt);
        ref[j][1]=CAST(ptr[j*128+96]);
    }
    auto stamp = [&](int p){
        __syncthreads();
        if(threadIdx.x==0) {
            unsigned long long ns;
            unsigned t,sm;
            asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(ns) :: "memory");
            asm volatile("mov.u32 %0, %%clock;" : "=r"(t));
            asm volatile("mov.u32 %0, %%smid;" : "=r"(sm));
            unsigned long long *z=time+2*((PVAL+1)*blockIdx.x+p);
            z[0]=ns; z[1]=((unsigned long long)sm<<32)|t;
        }
        __syncthreads();
    };
    bool good=true;
    stamp(0);
    #pragma unroll 1
    for(int p=0;p<PVAL;p++){
        TYPE v[JVAL][4]={};
        #pragma unroll 1
        for(int i=0;i<IVAL;i++){
            BODY
        }
        #pragma unroll
        for(int j=0;j<JVAL;j++){
            #pragma unroll
            for(int r=0;r<4;r++) good &= v[j][r]==ref[j][r%2];
        }
        stamp(p+1);
    }
    unsigned n=__syncthreads_count(good);
    if(threadIdx.x==0) atomicAdd(count,n);
}
'''.replace('TYPE',kind).replace('CAST',cast).replace('JVAL',str(J)).replace('PVAL',str(P)).replace('IVAL',str(I)).replace('BODY','\n'.join(seq))

def compile_all(dll, dump):
    dll,dump = (p.resolve(strict=True) for p in (dll,dump))
    check(SHA(dll.read_bytes())=='d9adefe6df8a585ddbfabeab4a3a374d7601faf32d31316df933be71bcb14240','NVRTC 13.2.51 expected')
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ['PATH']
    images = {}
    with os.add_dll_directory(str(dll.parent)),tempfile.TemporaryDirectory() as folder:
        lib = C.CDLL(str(dll))
        for tag in TAGS:
            m = {}
            cub,log = d.base.compile_only(lib,source(tag),'-O3',record=m)
            f = Path(folder)/(tag+'.cubin')
            f.write_bytes(cub)
            sass = subprocess.check_output([str(dump),'--dump-sass',str(f)],text=True,timeout=20)
            names = re.findall(r'/\*[0-9a-fA-F]+\*/\s+(?:@\S+\s+)?([A-Z][A-Z0-9_]*)',sass)
            m.update(regs=int(re.search(r'Used (\d+) registers',log)[1]),
                     local=sum(n in ('LDL','STL') for n in names),
                     mma={n:names.count(n) for n in sorted(set(names)) if 'MMA' in n})
            print(tag,m['regs'],m['local'],m['mma'],m['cubin_sha256'],flush=True)
            check(m['local']==0 and '0 bytes spill stores, 0 bytes spill loads' in log,'spills')
            check(sum(m['mma'].values())==2*J,'instruction count')
            images[tag] = cub,m
    return images

def plan():
    # 6 permutations per type. With each seed, each treatment occupies each
    # position once. Alternate the order of the two data types between rounds.
    for rep in range(6):
        seq = list(ARMS) if rep%2==0 else list(reversed(ARMS))
        k = rep//2
        for tag in TAGS[::(-1 if rep%2 else 1)]:
            for arm in seq[k:]+seq[:k]:
                yield rep,tag,SEEDS[rep%2],arm

def collect(images):
    info=d.gpu()
    check(info['driver']=='595.79' and info['gpu']=='NVIDIA GeForce RTX 5090 D v2','device')
    out = dict(gpu=info['gpu'],driver=info['driver'],n=N,ninst=NINST,images={k:v[1] for k,v in images.items()},
               tests=[],runs=[],inputs={})
    with ExitStack() as es:
        meter=d.Meter(es)
        out['idle']=d.wait_idle(meter,80)
        dev=d.Device(es)
        check(dev.nsm==SM,'SM')
        c=dev.call
        buf = np.empty((SM,P+1,2),np.uint64)
        tape = d.memory(dev,es,buf.nbytes)
        sh = 65536
        funcs,tables = {},{}
        for tag,(cub,m) in images.items():
            check(SHA(cub)==m['cubin_sha256'],'digest')
            f=dev.jit(es,cub)
            c('cuFuncSetAttribute',f,8,sh)
            active=d.i32()
            c('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(active),f,T,C.c_size_t(sh))
            check(active.value==1,'CTA')
            c('cuFuncGetAttribute',d.ref(active),4,f)
            check(active.value==m['regs'],'registers')
            funcs[tag]=f
            for seed in SEEDS:
                for arm,a in inputs(tag,seed).items():
                    tables[tag,seed,arm]=d.memory(dev,es,a.nbytes,a)
                    out['inputs'][f'{tag}_{seed}_{arm}']=SHA(a)
        def run(tag,seed,arm,n,corrupt=0):
            args=[dev.out,tape,tables[tag,seed,arm],d.u32(corrupt)]
            argv=(d.ptr*len(args))(*(C.addressof(k) for k in args))
            c('cuMemsetD8Async',dev.out,0,C.c_size_t(4),dev.stream)
            c('cuMemsetD8Async',tape,0,C.c_size_t(buf.nbytes),dev.stream)
            ms=d.interval(dev,funcs[tag],SM,T,sh,argv,n)
            good=d.u32()
            c('cuMemcpyDtoH_v2',d.ref(good),dev.out,C.c_size_t(4))
            check(good.value==(0 if corrupt else SM*T*n),('arithmetic',tag,arm,good.value,corrupt))
            # Timeline is the final launch of the group, never extrapolated
            # to the full group's CUDA event or the end-to-end elapsed time.
            c('cuMemcpyDtoH_v2',d.ptr(buf.ctypes.data),tape,C.c_size_t(buf.nbytes))
            sm=buf[:,:,1]>>32
            ns=buf[:,:,0].astype(np.int64)
            dt=np.diff(ns,axis=1)
            ticks=np.diff((buf[:,:,1]&0xffffffff).astype(np.int64),axis=1)%2**32
            check(len(set(sm[:,0]))==SM and np.all(sm==sm[:,:1]),'SM mapping')
            check(ns.min()>0 and dt.min()>0 and ticks.min()>0,'timestamps')
            return dict(ms=ms,good=good.value,cycles=int(ticks.sum()),ns=int(dt.sum()),
                        span=int(ns.max()-ns.min()),**meter.sample())
        for tag,seed,arm in tables:
            for corrupt in (0,1):
                r=run(tag,seed,arm,1,corrupt)
                out['tests'].append([tag,seed,arm,corrupt,r['good']])
        print('all operand checks passed',flush=True)
        deadline=time.perf_counter()+187
        for rep,tag,seed,arm in plan():
            groups=[]
            start=time.perf_counter()
            for warm in (True,False):
                boundary=time.perf_counter()
                while time.perf_counter()-boundary < (1.45 if warm else 1.55):
                    check(time.perf_counter()<deadline,'duration limit')
                    r=run(tag,seed,arm,N)
                    groups.append(dict(warm=warm,t=time.perf_counter()-start,**r))
            out['runs'].append(dict(rep=rep,tag=tag,seed=seed,arm=arm,groups=groups))
            if len(out['runs'])%6==0:print('round',rep+1,flush=True)
        out['last']=meter.sample()
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('nvrtc','cuobjdump'):p.add_argument(k,type=Path)
    p.add_argument('--device',type=Path)
    a=p.parse_args()
    check(not a.device or not a.device.exists(),'fresh output name')
    images=compile_all(a.nvrtc,a.cuobjdump)
    for tag in TAGS:
        for seed in SEEDS:
            data=inputs(tag,seed)
            check(all(x.shape==(W,J,4,32) and x.flags.c_contiguous for x in data.values()),'layout')
    check(len(list(plan()))==36,'protocol')
    if not a.device:return
    o=collect(images)
    print('GPU DONE',flush=True)
    with a.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(o,allow_nan=False,separators=(',',':')).encode(),compresslevel=3,mtime=0))

if __name__=='__main__':main()
