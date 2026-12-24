"""SM120 FP4 linear layer demonstrator. Multiply the same weights and activations two ways."""
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
import numpy as np
from probe import (Device,ExitStack,THREADS,ct,ptr,u64,ref,gpu,health,time,Path,
                   argparse,json,statistics)

M,N,K = 2720,1024,4096
# M output features, N inputs, K input features. Per warp: 32x32 output.
# Exactly representable in FP32 at this K. Sign-magnitude E2M1 encoding.
LUT=np.array([0,.5,1,1.5,2,3,4,6,0,-.5,-1,-1.5,-2,-3,-4,-6],dtype=np.float32)


def pack(x,rows,step,width=32):
    # Input [outer, nested tiles, lane group, step, register, lane in group, nibble]
    nt=width//rows
    v=x.reshape(len(x)//width,nt,rows,x.shape[1]//step,step//32,4,8)
    if rows==16:
        # A registers ordered by K half, row half. (Stored K=64 for both paths.)
        v=v.reshape(len(x)//32,nt,2,8,-1,2,4,8).transpose(0,4,1,3,6,5,2,7)
    else:
        v=v.transpose(0,3,1,2,5,4,6)
    return np.ascontiguousarray(v[...,::2] | (v[...,1::2]<<4))


def unpack(y,width=32):
    # C: warp, lane group, lane, 16x8 tile, 8-row half, adjacent column.
    return y.reshape(M//32,N//width,8,4,2,width//8,2,2).transpose(0,4,6,2,1,5,3,7).reshape(M,N)


def kernel(sp,width=32,depth=1,resident=0):
    if resident and (not sp or width!=32 or depth!=1 or resident not in (128,256,512,1024,2048,4096,8192)):
        raise ValueError('Invalid register-resident experiment')
    if width not in (32,64) or depth not in (1,2,4):
        raise ValueError('Unsupported tiling')
    k=128 if resident else K
    cols=width//8
    step=128 if sp else 64
    nb=4 if sp else 2
    op='mma.sp::ordered_metadata' if sp else 'mma'
    op+=f'.sync.aligned.m16n8k{step}.row.col.kind::mxf4nvf4.block_scale.scale_vec::4X.f32.e2m1.e2m1.f32.ue4m3'
    def vec(reg,i,n):
        return '{'+','.join(f'{reg}{i+j}' for j in range(n))+'}'
    md='meta, 0, ' if sp else ''
    code=[f"""
.version 9.1
.target sm_120a
.address_size 64
.visible .entry probe(.param .u64 ap, .param .u64 bp, .param .u64 cp) {{
.reg .u64 a0p,b0p,c0p,off;
.reg .u32 tid,w,l,row,col,idx,steps;
.reg .pred next;
.reg .b32 ra<{8*depth}>,rb<{nb*cols*depth}>,one,meta;
.reg .f32 d<{width}>;
ld.param.u64 a0p,[ap];
ld.param.u64 b0p,[bp];
ld.param.u64 c0p,[cp];
mov.u32 tid,%ctaid.x;
mov.u32 l,%tid.x;
mad.lo.u32 tid,tid,{THREADS},l;
shr.u32 w,tid,5;
and.b32 l,tid,31;
div.u32 row,w,{N//width};
rem.u32 col,w,{N//width};
mad.lo.u32 idx,row,{k//step*64},l;
mul.wide.u32 off,idx,16;
add.u64 a0p,a0p,off;
mad.lo.u32 idx,col,{k//step*cols*32},l;
mul.wide.u32 off,idx,{4*nb};
add.u64 b0p,b0p,off;
mul.wide.u32 off,tid,{width*4};
add.u64 c0p,c0p,off;
mov.u32 steps,{resident//4 if resident else k//step//depth};
mov.b32 one,0x38383838;
mov.b32 meta,0x44444444;
"""]
    code += [f'mov.f32 d{i},0.0;' for i in range(width)]
    if not resident:
        code += ['loop:']
    for j in range(2*depth):
        code.append(f'ld.global.v4.b32 {vec("ra",j*4,4)},[a0p+{j*512}];')
    for i in range(cols*depth):
        code.append(f'ld.global.v{nb}.b32 {vec("rb",i*nb,nb)},[b0p+{i*128*nb}];')
    if resident:
        code += ['loop:']
    math_start=len(code)
    for t in range(depth):
        for j in range(2):
            for i in range(cols):
                d=vec('d',(j*cols+i)*4,4)
                a=vec('ra',t*8+j*4,4)
                b=vec('rb',(t*cols+i)*nb,nb)
                code.append(f'{op} {d},{a},{b},{d},{md}one,{{0,0}},one,{{0,0}};')
    if resident:
        code += code[math_start:]*3
    else:
        code += [f'add.u64 a0p,a0p,{1024*depth};',f'add.u64 b0p,b0p,{128*nb*cols*depth};']
    code += ['sub.u32 steps,steps,1;', 'setp.ne.u32 next,steps,0;', '@next bra loop;']
    code += [f'st.global.v4.f32 [c0p+{j*16}],{vec("d",j*4,4)};' for j in range(width//4)]
    return '\n'.join(code+['ret;','}']).encode('ascii')


def problem(seed=41237,k=K):
    rng=np.random.default_rng(seed)
    nonzero=np.array([i for i,x in enumerate(LUT) if x],np.uint8)
    # Retain first two pairs out of four in every eight-element group.
    compact=rng.choice(nonzero,size=(M,k//2))
    full=np.zeros((M,k),np.uint8)
    full.reshape(M,-1,8)[:,:,:4]=compact.reshape(M,-1,4)
    inputs=rng.integers(0,16,(N,k),dtype=np.uint8)
    expected=LUT[full] @ LUT[inputs].T
    return full,compact,inputs,expected


def prepare(dev,stack,sp,data,width=32,depth=1,resident=0):
    full,compact,inputs,expected=data
    if full.shape!=(M,128 if resident else K) or compact.shape!=(M,full.shape[1]//2) or inputs.shape!=(N,full.shape[1]):
        raise ValueError('Wrong operand dimensions')
    if resident:
        expected=expected*resident
    a=pack(compact if sp else full,16,64)
    b=pack(inputs,8,128 if sp else 64,width)
    func=dev.jit(stack,kernel(sp,width,depth,resident))
    c=dev.call
    args=[]
    for x in (a,b):
        gpu_ptr=u64()
        c('cuMemAlloc_v2',ref(gpu_ptr),ct.c_size_t(x.nbytes))
        stack.callback(c,'cuMemFree_v2',gpu_ptr)
        c('cuMemcpyHtoD_v2',gpu_ptr,ptr(x.ctypes.data),ct.c_size_t(x.nbytes))
        args.append(gpu_ptr)
    # Device.out has enough room for M x N at 170 SM.
    if expected.nbytes>len(dev.buf):
        raise RuntimeError('Insufficient output buffer')
    args.append(dev.out)
    argv=(ptr*3)(*(ct.addressof(x) for x in args))

    def run():
        size=ct.c_size_t(expected.nbytes)
        c('cuMemsetD8Async',dev.out,255,size,dev.stream)
        c('cuEventRecord',dev.start,dev.stream)
        c('cuLaunchKernel',func,M*N//(width*THREADS),1,1,THREADS,1,1,0,dev.stream,argv,None)
        c('cuEventRecord',dev.end,dev.stream)
        c('cuEventSynchronize',dev.end)
        ms=ct.c_float()
        c('cuEventElapsedTime',ref(ms),dev.start,dev.end)
        if not 0 < ms.value < 12:
            raise RuntimeError('Event interval out of bounds')
        c('cuMemcpyDtoH_v2',dev.buf,args[2],size)
        actual=unpack(np.frombuffer(dev.buf,dtype=np.float32,count=M*N),width)
        if not np.array_equal(actual,expected):
            raise ValueError(f'{np.count_nonzero(actual!=expected)} values differ. '
                             f'First row {actual[0,:4]} vs {expected[0,:4]}')
        ops=2*M*N*full.shape[1]*(resident or 1)
        return dict(sparse=sp,ms=ms.value,effective_TOPS=ops/(ms.value*1e9),
                    max_abs_error=0,width=width,depth=depth)
    return run


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--standalone',action='store_true',help='Only for machines without the local miner')
    a=p.parse_args()
    if a.output.exists():
        raise FileExistsError(a.output)
    init=None if a.standalone else health()
    print('Preflight',gpu(),init,flush=True)
    data=problem()
    rows,checks=[],[]
    configs=[(False,32,1),(False,32,4),(True,32,1),(True,32,4),(True,64,2),(True,64,4)]
    def check():
        if init:
            curr=health()
            if (curr['uptime_s']<init['uptime_s'] or curr['accepted']<init['accepted']
                    or curr['invalid']>init['invalid']):
                raise RuntimeError('Stop due to health change')
    with ExitStack() as es:
        dev=Device(es)
        runners=[]
        for sp,width,depth in configs:
            check()
            run=prepare(dev,es,sp,data,width,depth)
            run()
            runners.append(run)
            time.sleep(0.25)
        for i in range(10):
            checks.append(dict(completed=len(rows),**gpu()))
            for run in (runners if i%2==0 else reversed(runners)):
                check()
                rows.append(run())
                if sum(r['ms'] for r in rows)>55:
                    raise RuntimeError('Combined timing budget exceeded')
                time.sleep(0.29)
    check()
    checks.append(dict(completed=len(rows),**gpu()))
    print('Postflight',gpu(),None if a.standalone else health())
    for sp,width,depth in configs:
        t=[r['effective_TOPS'] for r in rows if (r['sparse'],r['width'],r['depth'])==(sp,width,depth)]
        print(sp,width,depth,'min/median/max',*[round(v,2) for v in (min(t),statistics.median(t),max(t))])
    print('Total kernel intervals in ms',round(sum(r['ms'] for r in rows),4))
    out=dict(test='gemm',M=M,N=N,K=K,seed=41237,SMs=dev.nsm,threads=THREADS,
             numpy=np.__version__,miner_monitored=init is not None,checks=checks,rows=rows)
    with a.output.open('x',encoding='utf-8') as h:
        json.dump(out,h,indent=2)


if __name__=='__main__':
    main()


