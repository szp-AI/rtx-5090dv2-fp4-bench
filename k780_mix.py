"""Synthetic SM120a arithmetic controls. The DP4A work is independent of MMA.
DP4A contributes to mixed arithmetic TOPS only, never to a matrix or mining rate.
"""
from pathlib import Path
import os,re,ctypes as C,subprocess,tempfile,time,statistics as st,random
from collections import Counter
from contextlib import ExitStack
import k780_device as d
from k780_fixed import executable,digest,check,save,argparse
N=2048
A,B=0x17131d0d,0x14191b17
DOT=sum(a*b for a,b in zip(A.to_bytes(4,'little'),B.to_bytes(4,'little')))
def cases():
    for inst in ['u8','s8','u8k16','dp4a','nv4','ue8','mx4']:
        for ch in (4,8):yield inst,ch,0
    for p in [1,2,3,4,6,8,12,16]: yield 'u8',8,p

def code(inst,ch,dp):
    fp=inst in ['nv4','ue8','mx4']
    is_dp=inst=='dp4a'
    if is_dp:dp=1
    k=128 if fp else 16 if inst=='u8k16' else 32
    madd=0 if is_dp else 2*16*8*k
    unit=N*32//ch
    expect=unit*(64 if fp else (k//4)*DOT)
    check(max(expect,unit*dp*DOT)+100<2**31,'exact range')
    kind='float' if fp else 'int'
    code=[f'''extern "C" __global__ void probe(unsigned *out,unsigned a,unsigned b,unsigned scale,unsigned meta) {{
    {kind} acc[{ch}][4];
    unsigned dot[{ch}];
    #pragma unroll
    for(int i=0;i<{ch};i++) {{
        dot[i]=i+1;
        #pragma unroll
        for(int j=0;j<4;j++) acc[i][j]=i*4+j+1;
    }}
    #pragma unroll 1
    for(int t=0;t<{N};t++) {{''']
    for j in range(32):
        i=j%ch
        if not is_dp:
            if fp:
                fmt='ue4m3' if inst=='nv4' else 'ue8m0'
                scale=('mxf4.block_scale.scale_vec::2X' if inst=='mx4' else 'mxf4nvf4.block_scale.scale_vec::4X')
                pt='mma.sp::ordered_metadata.sync.aligned.m16n8k128.row.col.kind::'+scale+'.f32.e2m1.e2m1.f32.'+fmt
                args='{%4,%4,%4,%4},{%5,%5,%5,%5},{%0,%1,%2,%3},%6,0,%7,{0,0},%7,{0,0}'
                inputs='"r"(a),"r"(b),"r"(meta),"r"(scale)'
                ct='f'
            else:
                ty='s8' if inst=='s8' else 'u8'
                pt=f'mma.sync.aligned.m16n8k{k}.row.col.s32.{ty}.{ty}.s32'
                args=('{%4,%4,%4,%4},{%5,%5}' if k==32 else '{%4,%4},{%5}')+',{%0,%1,%2,%3}'
                inputs='"r"(a),"r"(b)'
                ct='r'
            dest=','.join(f'"+{ct}"(acc[{i}][{r}])' for r in range(4))
            code.append('asm volatile("'+pt+' {%0,%1,%2,%3},'+args+';" : '+dest+' : '+inputs+');')
        for l in range(dp):
            x=(j*dp+l)%ch
            code.append('asm volatile("dp4a.u32.u32 %0,%1,%2,%0;" : "+r"(dot['+str(x)+']) : "r"(a),"r"(b));')
    code.append('}\n bool good=true;')
    for i in range(ch):
        if not is_dp:
            for j in range(4):code.append(f'good &= (acc[{i}][{j}]=={expect+4*i+j+1});')
        if dp:code.append(f'good &= dot[{i}]=={unit*dp*DOT+i+1}u;')
    code.append('unsigned n=__syncthreads_count(good); if(threadIdx.x==0) atomicAdd(out,n); }')
    return '\n'.join(code),madd,dp*32*8

def compile_all(dll):
    folder=dll.parent
    obj=folder/'cuobjdump.exe'
    os.environ['PATH']=str(folder)+os.pathsep+os.environ['PATH']
    objs={}
    with os.add_dll_directory(str(folder)),tempfile.TemporaryDirectory() as tmp:
        lib=C.CDLL(str(dll))
        for inst,ch,r in cases():
            src,mat,dot=code(inst,ch,r)
            meta={}
            cub,log=d.base.compile_only(lib,src,'-O3',record=meta)
            label=f'{inst}_{ch}c_{r}d'
            f=Path(tmp)/'probe.cubin'
            f.write_bytes(cub)
            sass=subprocess.check_output([str(obj),'-sass',str(f)],text=True)
            ops=Counter(re.findall(r'/\*[0-9A-Fa-f]+\*/\s+(?:@!?U?P\w+\s+)?([A-Z][A-Z0-9]*)',sass))
            meta.update(inst=inst,chains=ch,dp_per_mma=r,mat_ops_per_warp=N*32*mat,
                        dot_ops_per_warp=N*32*dot,regs=int(re.search(r'(\d+) registers',log)[1]),
                        text_sha256=executable(cub)[0],counts=dict(ops))
            objs[label]=(cub,meta)
            print(label,meta['regs'],{k:v for k,v in ops.items() if 'MMA' in k or 'DP' in k},flush=True)
    return objs

class Test:
    def __init__(self,dev,es,cub,m,blocks):
        self.d=dev
        check(digest(cub)==m['cubin_sha256'] and len(cub)==m['cubin_bytes'],'wrong module image')
        self.f=dev.jit(es,cub)
        m['module_input_sha256']=digest(cub)
        self.m=m
        self.blocks=blocks
        self.warps=blocks*4
        self.ops=(m['mat_ops_per_warp']+m['dot_ops_per_warp'])*self.warps
        inst=m['inst']
        self.a,self.b=(0x22222222,0x22222222) if inst in ['nv4','ue8','mx4'] else (A,B)
        scale=0x38383838 if inst=='nv4' else 0x7f7f7f7f
        self.args=[dev.out,d.u32(self.a),d.u32(self.b),d.u32(scale),d.u32(0x44444444)]
        self.argv=(d.ptr*len(self.args))(*(C.addressof(x) for x in self.args))
    def run(self,n=1,wrong=False):
        c=self.d.call
        self.args[1].value=0 if wrong else self.a
        c('cuMemsetD8Async',self.d.out,0,C.c_size_t(4),self.d.stream)
        ms=d.interval(self.d,self.f,self.blocks,128,0,self.argv,n)
        v=d.u32()
        c('cuMemcpyDtoH_v2',d.ref(v),self.d.out,C.c_size_t(4))
        check(v.value==(0 if wrong else n*self.blocks*128),('lane count',self.m['inst'],v.value,n))
        return ms

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true')
    p.add_argument('--seconds',type=int,default=45,choices=[15,30,45,60,90,120,180,300])
    a=p.parse_args()
    check(not a.output.exists() and not a.output.with_suffix('.partial').exists(),'new file required')
    all_objs=compile_all(a.nvrtc.resolve(strict=True))
    out=dict(N=N,profiles={k:v[1] for k,v in all_objs.items()})
    if not a.device:
        save(a.output,out)
        return
    with ExitStack() as es:
        info=d.gpu()
        dev=d.Device(es)
        check(dev.nsm==170,'170 SMs required')
        meter=d.Meter(es)
        print('preflight',meter.sample(),flush=True)
        out.update(gpu=info['gpu'],driver=info['driver'],SMs=dev.nsm,threads=128,blocks=dev.nsm*8)
        tests={}
        for k,(cub,m) in all_objs.items():
            t=Test(dev,es,cub,m,out['blocks'])
            t.run(1,True)
            t.run(1)
            tests[k]=t
        out['lane_checks']=True
        trials=out['trials']=[]
        rng=random.Random(804)
        for i in range(12):
            names=list(tests)
            rng.shuffle(names)
            for name in names:
                t=tests[name]
                n=2 if t.m['dp_per_mma']>=8 else 5
                ms=t.run(n)
                m=meter.sample()
                trials.append(dict(rep=i,label=name,event_ms=ms,launches=n,**m))
        rates={}
        for k,t in tests.items():
            vals=[x for x in trials if x['label']==k]
            rates[k]=t.ops*sum(x['launches'] for x in vals)/1e9/sum(x['event_ms'] for x in vals)
        print('screen',sorted([(round(x,2),k) for k,x in rates.items()],reverse=True),flush=True)
        u8=max((k for k,t in tests.items() if t.m['inst'] in ('u8','s8','u8k16') and not t.m['dp_per_mma']),key=rates.get)
        mix=max((k for k,t in tests.items() if t.m['dp_per_mma']),key=rates.get)
        fp=max((k for k,t in tests.items() if t.m['inst'] in ('nv4','mx4','ue8')),key=rates.get)
        out['holds']=[]
        save(a.output,out)
        for k in (u8,mix,fp):
            t=tests[k]
            out['holds'].append(d.hold(k,t.run,t.ops,4,meter,a.seconds))
            save(a.output,out)
if __name__=='__main__':main()
