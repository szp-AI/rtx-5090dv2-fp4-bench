"""Measure independent scalar and matrix warps in each CTA. Synthetic operands only.
Install no persistent state. Windows x64 NVRTC 13.2 on one 170-SM card, 400 W.
"""
from k780_fixed import Path,d,digest,executable,check,C,ExitStack,argparse,os,random
from k780_mix import A,B,DOT
import json,gzip,re,subprocess,tempfile
from collections import Counter
import numpy as np

P,Q,NI,NS=128,192,64,2048
MODES=['int8','fp4','h16','h32','scalar']
def scalar(n):
    seq='\n'.join('asm volatile("fma.rn.f32 %0,%1,%1,%0;" : "+f"(v['+str(i%8)+']) : "f"(x));' for i in range(32))
    return f"""float v[8]={{}};
    #pragma unroll 1
    for(int i=0;i<{n};i++){{
    {seq}
    }}
    #pragma unroll
    for(int j=0;j<8;j++) good &= v[j]=={n*4}.0f;"""

def matrix(tag):
    if tag=='scalar':return 'float x=main_x;\n'+scalar(1024)
    kind='float' if tag in ('h32','fp4') else 'unsigned' if tag=='h16' else 'int'
    ct='f' if kind=='float' else 'r'
    n=2 if tag=='h16' else 4
    args='{%4,%4,%4,%4},{%5,%5},{%0,%1,%2,%3}'
    inputs='"r"(a),"r"(b)'
    if tag=='int8':
        p='mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32'
        want=str(128*8*DOT)
    if tag=='fp4':
        p='mma.sp::ordered_metadata.sync.aligned.m16n8k128.row.col.kind::mxf4nvf4.block_scale.scale_vec::4X.f32.e2m1.e2m1.f32.ue4m3'
        args='{%4,%4,%4,%4},{%5,%5,%5,%5},{%0,%1,%2,%3},%6,0,%7,{0,0},%7,{0,0}'
        inputs+=',"r"(meta),"r"(scale)'
        want='8192.0f'
    if tag=='h32':
        p='mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32'
        want='2048.0f'
    if tag=='h16':
        p='mma.sync.aligned.m16n8k16.row.col.f16.f16.f16.f16'
        args='{%2,%2,%2,%2},{%3,%3},{%0,%1}'
        want='0x68006800u'
    dest='{'+','.join('%'+str(i) for i in range(n))+'}'
    src=[f'{kind} acc[16][{n}]={{}};\n#pragma unroll 1\nfor(int i=0;i<{NI};i++){{']
    for j in range(32):
        regs=','.join(f'"+{ct}"(acc[{j%16}][{r}])' for r in range(n))
        src.append(f'asm volatile("{p} {dest},{args};" : {regs} : {inputs});')
    src.append('}\n#pragma unroll\nfor(int j=0;j<16;j++) {\n#pragma unroll')
    src.append(f'for (int u=0;u<{n};u++)good &= acc[j][u]=={want};\n}}')
    return '\n'.join(src)

def generate(tag,leader=0):
    return r'''
__device__ __forceinline__ void record(unsigned long long *dst,int j,bool writer){
    __syncwarp();
    if(writer){
      unsigned long long ns;
      unsigned clock,sm;
      asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(ns) :: "memory");
      asm volatile("mov.u32 %0, %%clock;" : "=r"(clock));
      asm volatile("mov.u32 %0, %%smid;" : "=r"(sm));
      dst[2*j]=ns;
      dst[2*j+1]=((unsigned long long)sm<<32)|clock;
    }
    __syncwarp();
}
extern "C" __global__ void probe(unsigned *out,unsigned long long *times,
    unsigned a,unsigned b,unsigned meta,unsigned scale,float main_x,float x) {
    const int t=threadIdx.x;
    bool good=true;
    unsigned long long *dst=times+blockIdx.x*STRIDE;
    __syncthreads();
    if(t<256) {
      record(dst,0,t==0);
      #pragma unroll 1
      for(int part=0;part<PRIMARY;part++) {
        MAT
        record(dst,part+1,t==0);
      }
    }else{
      dst+=2*(PRIMARY+1);
      record(dst,0,t==256);
      #pragma unroll 1
      for(int part=0;part<SECONDARY;part++){
        SCALAR
        record(dst,part+1,t==256);
      }
    }
    unsigned n=__syncthreads_count(good);
    if(t==0)atomicAdd(out,n);
}
'''.replace('STRIDE',str(2*(P+Q+2))).replace('PRIMARY',str(P)).replace('SECONDARY',str(Q)).replace('MAT',matrix(tag)).replace('SCALAR',scalar(NS)).replace('t==0);','t=='+str(leader)+');')

def build(dll,leader=0):
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ['PATH']
    ret={}
    with os.add_dll_directory(str(dll.parent)),tempfile.TemporaryDirectory() as tmp:
        lib=C.CDLL(str(dll))
        for tag in MODES:
            source=generate(tag,leader)
            m={}
            cub,log=d.base.compile_only(lib,source,'-O3',record=m)
            path=Path(tmp)/'probe.cubin'
            path.write_bytes(cub)
            s=subprocess.check_output([str(dll.parent/'cuobjdump.exe'),'-sass',str(path)],text=True)
            ops=Counter(re.findall(r'/\*[0-9A-Fa-f]+\*/\s+(?:@!?U?P\w+\s+)?([A-Z][A-Z0-9]*)',s))
            m.update(text_sha256=executable(cub)[0],counts=dict(ops),regs=int(re.search(r'(\d+) registers',log)[1]))
            print(tag,m['regs'],{k:v for k,v in ops.items() if 'MMA' in k or 'FFMA' in k},flush=True)
            check(sum(v for k,v in ops.items() if 'MMA' in k)==(0 if tag=='scalar' else 32),'MMA count')
            ret[tag]=(cub,m)
    return ret
class Runner:
    def __init__(self,dev,es,obj,nt=384):
        self.d=dev
        self.sh=65536
        self.nt=nt
        check(nt in (256,288,320,352,384),'warp groups')
        self.host=np.empty((170,P+Q+2,2),np.uint64)
        self.mem=d.memory(dev,es,self.host.nbytes)
        self.func={}
        for tag,(cub,m) in obj.items():
            check(digest(cub)==m['cubin_sha256'],'module image')
            f=dev.jit(es,cub)
            self.func[tag]=f
            m['module_input_sha256']=digest(cub)
            c=dev.call
            c('cuFuncSetAttribute',f,8,self.sh)
            active=d.i32()
            c('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(active),f,self.nt,C.c_size_t(self.sh))
            check(active.value==1,'CTA residency')
    def run(self,tag,wrong=None):
        c=self.d.call
        a,b=(A,B) if tag=='int8' else (0x22222222,)*2 if tag=='fp4' else (0x3c003c00,)*2
        args=[self.d.out,self.mem,d.u32(0 if wrong=='primary' else a),d.u32(b),d.u32(0x44444444),d.u32(0x38383838),
              C.c_float(0 if wrong=='primary' else 1),C.c_float(0 if wrong=='secondary' else 1)]
        n=4 if wrong else 170
        argv=(d.ptr*len(args))(*(C.addressof(k) for k in args))
        c('cuMemsetD8Async',self.d.out,0,C.c_size_t(4),self.d.stream)
        c('cuMemsetD8Async',self.mem,0,C.c_size_t(self.host.nbytes),self.d.stream)
        ms=d.interval(self.d,self.func[tag],n,self.nt,self.sh,argv,1)
        ok=d.u32()
        c('cuMemcpyDtoH_v2',d.ref(ok),self.d.out,C.c_size_t(4))
        expected=n*(self.nt-256 if wrong=='primary' else 256 if wrong=='secondary' else self.nt)
        check(ok.value==expected,('lane count',tag,wrong,ok.value,expected))
        if wrong:return ok.value
        c('cuMemcpyDtoH_v2',d.ptr(self.host.ctypes.data),self.mem,C.c_size_t(self.host.nbytes))
        sid=self.host[:,:P+1 if self.nt==256 else P+Q+2,1]>>32
        check(np.all(sid==sid[:,:1]) and len(set(sid[:,0]))==170,'SM mismatch')
        ticks=(self.host[:,:,1]&0xffffffff).astype(np.int64)
        times=self.host[:,:,0].astype(np.int64)
        start=times[:,:P+1].min() if self.nt==256 else times.min()
        out=dict(tag=tag,event_ms=ms,ids=sid[:,0].tolist(),good=ok.value)
        check(start>0,'missing stamp')
        for key,sl in [('primary',slice(None,P+1)),('secondary',slice(P+1,None))]:
            if self.nt==256 and key=='secondary':continue
            ns=times[:,sl]
            cycles=np.diff(ticks[:,sl],axis=1)%2**32
            check(np.all(np.diff(ns,axis=1)>0) and np.all(cycles>0),'stamp order')
            out[key]=dict(start=(ns[:,0]-start).tolist(),ns=np.diff(ns,axis=1).tolist(),ticks=cycles.tolist())
        return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true')
    p.add_argument('--reps',type=int,default=7,choices=range(1,13))
    p.add_argument('--threads',type=int,choices=[256,288,320,352,384],default=384)
    global NS,Q,MODES
    p.add_argument('--short',action='store_true',help='four times as many scalar checkpoints for the same work')
    p.add_argument('--lead-warp',type=int,choices=[0,1],default=0)
    a=p.parse_args()
    if a.short:NS,Q,MODES=512,768,['int8','fp4','scalar']
    check(not a.output.exists() and a.output.name.endswith('.json.gz'),'new compressed output')
    dll=a.nvrtc.resolve(strict=True)
    obj=build(dll,a.lead_warp*32)
    out=dict(profiles={k:m for k,(_,m) in obj.items()},nvrtc=digest(dll.read_bytes()),
             primary=P,secondary=Q,main_iters=NI,scalar_iters=NS,rows=[])
    if a.device:
        with ExitStack() as es:
            info=d.gpu()
            dev=d.Device(es)
            meter=d.Meter(es)
            check(dev.nsm==170,'target')
            t=Runner(dev,es,obj,a.threads)
            out['threads']=a.threads
            out['lead_warp']=a.lead_warp
            out.update(pre=d.wait_idle(meter,18),gpu=info['gpu'],driver=info['driver'],negative={})
            for tag in MODES:
                out['negative'][tag]=[t.run(tag,side) for side in ['primary','secondary']]
                t.run(tag)
                meter.sample()
            rng=random.Random(100913)
            for rep in range(a.reps):
                order=list(MODES)
                rng.shuffle(order)
                for tag in order:
                    row=t.run(tag)
                    row.update(rep=rep,**meter.sample())
                    out['rows'].append(row)
                print('pass',rep,flush=True)
            out['final']=meter.sample()
    with a.output.open('xb') as f:f.write(gzip.compress(json.dumps(out,separators=(',',':')).encode(),compresslevel=4,mtime=0))
if __name__=='__main__':main()
