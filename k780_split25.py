"""Rebuild five R25 arithmetic-only images and matched all-MMA controls.
Uses packed values without jobs, identities, pool access or mining integration.
"""
from contextlib import ExitStack
from pathlib import Path
import ctypes as C
import os, random, re, tempfile, time
import numpy as np
import k780_issue as issue
from k780_issue import N, d, r, check, digest, guard

# The local R25 interleave23 template is factored so the exact 45 sites remain reproducible.
HEADER = r'''// Offline arithmetic stress model. Packed unsigned K32 planes [CTA,steps,416,8].
// A is first 160 rows, B next 256 columns. No miner or protocol interface.
using U=unsigned;
__device__ __forceinline__ U rd(const U *s) {
    U x; asm volatile("ld.shared.u32 %0,[%1];":"=r"(x):"r"((U)__cvta_generic_to_shared(s)):"memory");
    return x;
}
// TILES = number of DP4A output fragments out of 320 per CTA.
static_assert(TILES>=80 && TILES<=112);
template<int N> __device__ __forceinline__ void mixed(U *a,U *b,int r,int col,int l,U (&acc)[5][8][4]){
'''
MMA = r'''            int x=(r+i*16)*8;
            U a0=rd(a+x+l%4),a1=rd(a+x+64+l%4),a2=rd(a+x+l%4+4),a3=rd(a+x+64+l%4+4);
            #pragma unroll
            for(int j=2+(i<N-10);j<8;j++){
                int y=(col+j*8+l/4)*8+l%4;
                U b0=rd(b+y),b1=rd(b+y+4);
                asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 "
                  "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};"
                  :"+r"(acc[i][j][0]),"+r"(acc[i][j][1]),"+r"(acc[i][j][2]),"+r"(acc[i][j][3])
                  :"r"(a0),"r"(a1),"r"(a2),"r"(a3),"r"(b0),"r"(b1));
            }'''
DOT = r'''            U bv[6];
            #pragma unroll
            for(int j=0;j<(N==10?2:3);j++){
                int y=(col+8*j+2*(l%4))*8+q;
                bv[2*j]=rd(b+y);bv[2*j+1]=rd(b+y+8);
            }
            #pragma unroll
            for(int i=0;i<5;i++){
                int x=(r+i*16)*8+q;
                U av[2]={rd(a+x),rd(a+x+64)};
                #pragma unroll
                for(int j=0;j<(2+(i<N-10));j++){
                    #pragma unroll
                    for(int h=0;h<4;h++)
                        asm volatile("dp4a.u32.u32 %0,%1,%2,%0;":"+r"(acc[i][j][h]):"r"(av[h/2]),"r"(bv[2*j+h%2]));
                }
            }'''
TAIL = r'''}
extern "C" __global__ __maxnreg__(244)
void interleave23(const U* planes,U* out,U* trace,int steps) {
    __shared__ U stage[2][416*8];
    __shared__ U fold[16][256];
    if(blockDim.x!=256 || steps<4 || steps>2048 || steps%4) return;
    int t=threadIdx.x,w=t/32,l=t%32,r=(w/4)*80+l/4,col=(w%4)*64;
    U acc[5][8][4]={};
    const U* base=planes+((unsigned long long)blockIdx.x)*steps*3328;
    #pragma unroll
    for(int z=0;z<13;z++) stage[0][t+256*z]=base[t+256*z];
    __syncthreads();
    #pragma unroll 1
    for(int k=0;k<steps;k++) {
        U* a=stage[k&1];U* b=a+160*8;
        if(k+1<steps){
            #pragma unroll
            for(int z=0;z<13;z++) stage[(k+1)&1][t+256*z]=base[(k+1)*3328+t+256*z];
        }
        // The choice is warp uniform. Both branches rejoin before the CTA barrier.
        if(w<TILES%8) mixed<TILES/8+1>(a,b,r,col,l,acc);
        else mixed<TILES/8>(a,b,r,col,l,acc);
        if((k&3)==3){
            U x=0;
            #pragma unroll
            for(int i=0;i<160;i++) x^=acc[i/32][(i/4)%8][i%4];
            int slot=(k/4)%16;
            if(k>=64){U z=fold[slot][t];x^=(z<<13)|(z>>19);}
            fold[slot][t]=x;
        }
        __syncthreads();
    }
    #pragma unroll
    for(int v=0;v<160;v++){
        int y=r+(v/32)*16+8*((v/2)%2),x=col+(v/4)%8*8+2*(l%4)+v%2;
        out[blockIdx.x*40960+y*256+x]=acc[v/32][(v/4)%8][v%4];
    }
    for(int i=0;i<16 && i*4<steps;i++) trace[blockIdx.x*4096+i*256+t]=fold[i][t];
}
'''
PIN = {
  "95": [
    "e7d8c282eb07330be54912f883827a58460124f5db84edf30b1944bfc9a722c3",
    "16e6dbaa5d96dcf4374bf2662f4a54c6d34946e544b95626408126de255aa4b6",
    234
  ],
  "96": [
    "2b250df3b782e314e3235d61e8073043d02bb20c7383bebea2ea174ad5e49f18",
    "86f1f0050f5dffe95243a476dc275517835ead36f3de78994cd17670eea6b48f",
    238
  ],
  "100": [
    "e93d33009938739a887d8664f176310a40069beb8b15ff687a82aa12cf20bff8",
    "9b4e88a24ba274be4eeb334c1033b8ba55d27fdb03acf5c7b8452dd385de4616",
    230
  ],
  "96r": [
    "2533b56a6f35a64b4a23d59d4b7591525dca77aeb2ecebf99bffcb319966e1ab",
    "cca11de723a56e64c3e4a4cef3aa893ead1986ea2e53c6a285934d336c40be93",
    229
  ],
  "96x": [
    "5e35cee9a19e3e290cbb37ad2ac1ae20e68f322c9eb5ca77a57ecf7d3038d694",
    "ad053c367015d24ce1c3189a80a1597e94b6a4271bb20ed6d6479431510c1f6e",
    244
  ]
}
CPU = {250187:["6a406af3a70332fdd5f995ab4b8b8f00f4bf6dfa32b3d657c119b04ae50fe5af","e738cd03686b7a573b86359eb2027cb05b17277ffd49f8c8dd50298b4e60eeca","0a76600f0221e9472046185c06f3ba641caa369b5e021495664bf8589e61740d"],
       250207:["1402eeea3296c45592e5fd2721f648c8dc7093e3a3e8d21bb5bb88b198eac9a2","9c9852f8c0e49961337538c796ca49e444ee6e4ee9eadf8335e5699253bd6fa2","78d2304154672ace8c774235c2725fd9199ae15641ba1fbe9144ca276ecc385d"]}
BASE=('0','95','96','100','96r','96x')
GRID=('0','95','96','100','96r','96x')
STEPS=512
REPEAT=32
SEEDS=(251417,251473)


def source(tag,grid):
    n=int(tag.rstrip('rx'))
    cap=240 if tag=='96r' else 244
    head=HEADER
    tail=TAIL.replace('__maxnreg__(244)',f'__maxnreg__({cap})')
    body=''
    if n:
        for q in range(9):
            for i in range(5):
                body+=f'#if SLOT_{i} == {q}\n        {{ constexpr int i={i};\n'+MMA+'\n        }\n#endif\n'
            if q!=8:body+='        { constexpr int q=%d;\n'%q+DOT+'\n        }\n'
    else:
        head=head.replace('TILES>=80','TILES>=0')
        body='        #pragma unroll\n        for(int i=0;i<5;i++){\n'+MMA.replace('2+(i<N-10)','0')+'\n        }\n'
    text=head+body+tail
    if tag=='96x':
        text=text.replace('using U=unsigned;', '''using U=unsigned;
// R25 host model independently checks both pages. No change in global layout or work.
// Physical word = row*8 + (word_in_row ^ (row & 4)).''')
        text=text.replace('[t+256*z]=base','[(t^((t&32)>>3))+256*z]=base')
        text=text.replace('int x=(r+i*16)*8;', 'int x=(r+i*16)*8; int q0=(l%4)^((l&16)>>2), q1=q0^4;')
        for a in ('a+x+64','a+x'):
            text=text.replace(a+'+l%4+4)',a+'+q1)').replace(a+'+l%4)',a+'+q0)')
        text=text.replace('int y=(col+j*8+l/4)*8+l%4;','int y=(col+j*8+l/4)*8;')
        text=text.replace('b0=rd(b+y),b1=rd(b+y+4);','b0=rd(b+y+q0),b1=rd(b+y+q1);')
        text=text.replace('int y=(col+8*j+2*(l%4))*8+q;', 'int y=(col+8*j+2*(l%4))*8+(q^((l&2)<<1));')
        text=text.replace('int x=(r+i*16)*8+q;', 'int x=(r+i*16)*8+(q^((l&16)>>2));')
    if grid:
        # Unique 17x10 output tiles, share only legitimate inputs. No identical work counted twice.
        text=text.replace('const U* base=planes+((unsigned long long)blockIdx.x)*steps*3328;',
            '''const U *left=planes+(blockIdx.x/10)*steps*1280;
    const U *right=planes+17*steps*1280+(blockIdx.x%10)*steps*2048;''')
        for off in ('','(k+1)*3328+'):
            base='base['+off+'t+256*z]'
            idx='(k+1)*' if off else '0*'
            text=text.replace(base,'(z<5 ? left['+idx+'1280+t+256*z] : right['+idx+'2048+t+256*(z-5)])')
        check('base[' not in text,'index replacement')
    return '#define TILES %d\n'%n+''.join(f'#define SLOT_{i} {x}\n' for i,x in enumerate('02467'))+text


def build(lib,args,tmp):
    bins={}
    for grid,arms in ((False,BASE),(True,GRID)):
        for tag in arms:
            key=('grid-' if grid else 'packed-')+tag
            code=source(tag,grid)
            rec={}
            if not grid and tag in PIN:check(digest(code.encode())==PIN[tag][1],key+' source')
            cub,log=d.base.compile_only(lib,code,'-O3',record=rec)
            regs=int(re.search(r'Used (\d+) registers',log)[1])
            check('43008 bytes smem' in log and '0 bytes spill stores, 0 bytes spill loads' in log,(key,log))
            if not grid and tag in PIN:check([digest(cub),rec['unit_sha256'],regs]==PIN[tag],(key,digest(cub)))
            lines=issue.sass(args,cub,tmp)
            stat={op:sum(bool(re.search(r'\b'+op+r'\.',s)) for s in lines) for op in ('IMMA','IDP','LDG','LDS')}
            check(stat['IMMA']>0 and (stat['IDP']>0)==(tag!='0'),(key,stat))
            print(key,regs,stat,rec['cubin_sha256'][:12],flush=True)
            bins[key]=cub,dict(audit=rec,regs=regs,static_sites=stat)
    return bins


def panel(seed):
    rng=np.random.default_rng(seed)
    v=rng.integers(0,256,(68,416,32),dtype=np.uint8)
    for k in (0,63,64,67):
        v[k,::11]=255
        v[k,1::11]=0
    return v, v[None,:,:160],v[None,:,160:]


def panels(seed):
    rng=np.random.default_rng(seed)
    a,b=(rng.integers(0,256,shape,dtype=np.uint8) for shape in
         ((17,STEPS,160,32),(10,STEPS,256,32)))
    return a,b


def reference(a,b):
    # Exact integer products in FP64. Each sum is bounded by 255**2 * 16384 < 2**31.
    m,s,_,_=a.shape
    n=len(b)
    mat=np.zeros((m*160,n*256),'<u4')
    folds=np.zeros((m*n,16,256),'<u4')
    for j in range(s//4):
        def part(x):
            return x[:,4*j:4*j+4].transpose(0,2,1,3).reshape(-1,128).astype('d')
        mat+=(part(a)@part(b).T).astype('<u4')
        # Fold axes for every lane, independent of mixed-dot assignment.
        x=mat.reshape(m,2,10,8,n,4,8,4,2)
        v=np.bitwise_xor.reduce(x,axis=(2,6,8)).transpose(0,3,1,4,2,5).reshape(-1,256)
        prev=folds[:,j%16]
        prev[:]=v^(prev<<13)^(prev>>19)
    return np.ascontiguousarray(mat.reshape(m,160,n,256).transpose(0,2,1,3)).reshape(-1,40960),folds.reshape(-1,4096)


def small(seed):
    v,a,b=panel(seed)
    out,fold=reference(a,b)
    check([digest(x) for x in (v,out,fold)]==CPU[seed],'pinned independent reference')
    return v,out,fold


def module(dev,es,cub,stat):
    check(digest(cub)==stat['audit']['cubin_sha256'],'image')
    mod,func=d.ptr(),d.ptr()
    buf=C.create_string_buffer(cub)
    dev.call('cuModuleLoadData',d.ref(mod),buf)
    es.callback(dev.call,'cuModuleUnload',mod)
    dev.call('cuModuleGetFunction',d.ref(func),mod,b'interleave23')
    x=C.c_int()
    for attr,expect in ((1,43008),(4,stat['regs'])):
        dev.call('cuFuncGetAttribute',d.ref(x),attr,func)
        check(x.value==expect,('resource',attr,x.value,expect))
    dev.call('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(x),func,256,C.c_size_t(0))
    check(x.value==1,'CTA count')
    return func


class Output:
    def __init__(self,dev,es,ref):
        self.dev,self.ref=dev,ref
        self.host=np.empty(ref.size+8192,'<u4')
        self.raw=d.memory(dev,es,self.host.nbytes)
        self.ptr=d.u64(self.raw.value+16384)
    def clear(self):
        self.dev.call('cuMemsetD8Async',self.raw,0xa5,C.c_size_t(self.host.nbytes),self.dev.stream)
        self.dev.call('cuStreamSynchronize',self.dev.stream)
    def verify(self):
        self.dev.call('cuMemcpyDtoH_v2',d.ptr(self.host.ctypes.data),self.raw,C.c_size_t(self.host.nbytes))
        check(np.all(self.host[:4096]==0xa5a5a5a5) and np.all(self.host[-4096:]==0xa5a5a5a5),'guard')
        got=self.host[4096:-4096].reshape(self.ref.shape)
        if not np.array_equal(got,self.ref):
            i,j=np.argwhere(got!=self.ref)[0]
            raise ValueError(('output',got.shape,int(i),int(j),int(got[i,j]),int(self.ref[i,j]),int(np.count_nonzero(got!=self.ref))))


def upload(dev,ptr,x,off=0):
    check(x.flags.c_contiguous,'upload')
    dev.call('cuMemcpyHtoD_v2',d.u64(ptr.value+off),d.ptr(x.ctypes.data),C.c_size_t(x.nbytes))


def order(seed):
    rng=random.Random(seed+1249)
    for i in range(3):
        tags=['packed-'+x for x in BASE]+['grid-'+x for x in GRID]
        rng.shuffle(tags)
        for j,s in enumerate((tags,tags[::-1])):
            for key in s:yield i*2+j,key


def collect(args,bins):
    with ExitStack() as es:
        dev,meter,report=issue.enter(es,args)
        check(d.gpu()['free_MiB']>=3200,'memory')
        modules={k:module(dev,es,*v) for k,v in bins.items()}
        report.update(images={k:v[1] for k,v in bins.items()},validation=[],rows=[],references={})
        with ExitStack() as ss:
            buf=d.memory(dev,ss,68*416*32)
            for seed in CPU:
                guard()
                v,out,fold=small(seed)
                upload(dev,buf,v)
                dst,tr=Output(dev,ss,out),Output(dev,ss,fold)
                steps=d.u32(68)
                vec=(d.ptr*4)(*(C.addressof(x) for x in (buf,dst.ptr,tr.ptr,steps)))
                for tag in BASE:
                    dst.clear();tr.clear()
                    key='packed-'+tag
                    d.interval(dev,modules[key],1,256,0,vec,1)
                    dst.verify();tr.verify()
                    report['validation'].append([seed,key])
                print('Pinned CPU reference matched on device',seed,flush=True)
        for seed in SEEDS:
            guard()
            a,b=panels(seed)
            out,fold=reference(a,b)
            report['references'][seed]=[digest(x) for x in (a,b,out,fold)]
            print('Full CPU reference',seed,report['references'][seed][2][:16],flush=True)
            with ExitStack() as ss:
                guard()
                blocks=d.memory(dev,ss,N*STEPS*416*32)
                grid=d.memory(dev,ss,a.nbytes+b.nbytes)
                upload(dev,grid,a);upload(dev,grid,b,a.nbytes)
                for i in range(N):
                    v=np.concatenate((a[i//10],b[i%10]),axis=1)
                    upload(dev,blocks,v,i*v.nbytes)
                dst,tr=Output(dev,ss,out),Output(dev,ss,fold)
                steps=d.u32(STEPS)
                def run(key,n):
                    src=grid if key.startswith('grid-') else blocks
                    vec=(d.ptr*4)(*(C.addressof(x) for x in (src,dst.ptr,tr.ptr,steps)))
                    dst.clear();tr.clear()
                    t=time.perf_counter_ns()
                    ms=d.interval(dev,modules[key],N,256,0,vec,n)
                    wall=time.perf_counter_ns()-t
                    met=meter.sample()
                    dst.verify();tr.verify()
                    return dict(key=key,seed=seed,ns=round(ms*1e6),wall=wall,meter=met,n=n)
                dev.call('cuCtxSynchronize')
                for key in modules:
                    print('checking',key,flush=True)
                    run(key,1)
                    report['validation'].append([seed,key])
                guard()
                print('Passed all 170-CTA checks',seed,flush=True)
                for j,(batch,key) in enumerate(order(seed)):
                    if j%4==0:guard()
                    report['rows'].append(dict(batch=batch,**run(key,REPEAT)))
                    if j%12==11:print('round',batch,key,report['rows'][-1]['meter'],flush=True)
        guard()
        r.write_new(args.device,report)


if __name__=='__main__':
    args=r.parse(__doc__)
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        bins=build(issue.tools(args),args,tmp)
    if args.device:collect(args,bins)
