"""Read-only configuration, short CUDA FP4 instruction probes. Windows x64 + Python 3.10+."""
import argparse
import ctypes as ct
import json
import os
from pathlib import Path
import statistics
import struct
import subprocess
import time
import urllib.request
from contextlib import ExitStack

ptr, u32, u64, i32, ref = ct.c_void_p, ct.c_uint32, ct.c_uint64, ct.c_int32, ct.byref
THREADS, UNROLL = 128, 32
SYS = Path(os.environ['SystemRoot']) / 'System32'


def source(sparse, chains, fmt='ue4m3'):
    """One warp computes a 16x8 output. Register-resident operands, separate C/D chains."""
    op = 'mma.sp::ordered_metadata' if sparse else 'mma'
    k = 128 if sparse else 64
    kind = 'mxf4nvf4' if fmt != 'mx' else 'mxf4'
    vec = 4 if fmt != 'mx' else 2
    sf = 'ue4m3' if fmt == 'ue4m3' else 'ue8m0'
    op += (f'.sync.aligned.m16n8k{k}.row.col.kind::{kind}.block_scale.'
           f'scale_vec::{vec}X.f32.e2m1.e2m1.f32.{sf}')
    head = f"""
.version 9.1
.target sm_120a
.address_size 64
.visible .entry probe(.param .u64 result, .param .u32 rounds,
    .param .b32 aa, .param .b32 bb, .param .b32 sa,
    .param .b32 sb, .param .b32 meta, .param .u64 stamps) {{
.reg .u64 base, addr, begin, finish, logaddr, offset;
.reg .u32 i, t, block, nt;
.reg .pred more, leader;
.reg .b32 a, b, s1, s2, e;
.reg .f32 d<{4*chains}>;
ld.param.u64 base,[result];
ld.param.u32 i,[rounds];
ld.param.b32 a,[aa];
ld.param.b32 b,[bb];
ld.param.b32 s1,[sa];
ld.param.b32 s2,[sb];
ld.param.b32 e,[meta];
mov.u32 t,%tid.x;
mov.u32 nt,%ntid.x;
mov.u32 block,%ctaid.x;
setp.eq.u32 leader,t,0;
ld.param.u64 logaddr,[stamps];
mul.wide.u32 offset,block,16;
add.u64 logaddr,logaddr,offset;
mad.lo.u32 t,block,nt,t;
mul.wide.u32 addr,t,{16*chains};
add.u64 addr,base,addr;
"""
    lines = [head]
    for j in range(4*chains):
        lines.append(f'mov.f32 d{j},{j}.0;')
    regs = ['{' + ','.join(f'd{i*4+j}' for j in range(4)) + '}' for i in range(chains)]
    lines += ['mov.u64 begin,%globaltimer;', 'bar.sync 0;', 'loop:']
    mid = '{b,b,b,b}' if sparse else '{b,b}'
    md = 'e, 0, ' if sparse else ''
    for j in range(UNROLL):
        r = regs[j % chains]
        lines.append(f'{op} {r}, {{a,a,a,a}}, {mid}, {r}, {md}s1, {{0,0}}, s2, {{0,0}};')
    lines += ['sub.u32 i,i,1;', 'setp.ne.u32 more,i,0;', '@more bra loop;']
    for j,r in enumerate(regs):
        lines.append(f'st.global.v4.f32 [addr+{16*j}],{r};')
    lines += ['bar.sync 0;', 'mov.u64 finish,%globaltimer;',
              '@leader st.global.v2.u64 [logaddr],{begin,finish};', 'ret;', '}']
    return '\n'.join(lines).encode('ascii')


def gpu():
    fields = 'name,power.limit,driver_version,clocks.gr,clocks.mem,memory.free,temperature.gpu'
    lines = subprocess.check_output([str(SYS/'nvidia-smi.exe'), '--query-gpu='+fields,
                                    '--format=csv,noheader,nounits'], text=True, timeout=6).strip().splitlines()
    if len(lines) != 1:
        raise ValueError('Exactly one physical GPU required')
    name,limit,driver,gr,mem,free,temp = map(str.strip, lines[0].split(','))
    if float(limit) != 400 or int(temp) >= 65 or int(free)<2048:
        raise RuntimeError('Stop: require 400 W limit, core <65 C, >=2048 MiB free')
    return dict(gpu=name, limit_W=float(limit), driver=driver, graphics_MHz=int(gr),
                memory_MHz=int(mem), free_MiB=int(free), temp_C=int(temp))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError('Local redirect refused')


def health():
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with op.open('http://127.0.0.1:12001/summary', timeout=3) as h:
        m = json.loads(h.read(65536))
    if m['pool']['connected'] is not True or m['algo'] != 'pearl' or float(m['hashrate'])<=0:
        raise RuntimeError('Stop: check local miner')
    return dict(uptime_s=int(m['uptime']),accepted=int(m['accepted_shares']),
                invalid=int(m['invalid_shares']), TH_s=round(float(m['hashrate'])/1e12,3))


class Device:
    def call(self, fn, *args):
        status = getattr(self.lib,fn)(*args)
        if status:
            error = ct.c_char_p()
            self.lib.cuGetErrorString(status,ref(error))
            raise RuntimeError(f'{fn} failed ({status}): {error.value!r}')

    def __init__(self, stack):
        self.lib = ct.WinDLL(str(SYS/'nvcuda.dll'))
        c = self.call
        c('cuInit',0)
        num = i32()
        c('cuDeviceGetCount',ref(num))
        if num.value!=1 or (self.attr(75),self.attr(76)) != (12,0):
            raise RuntimeError('Requires one CUDA device of compute capability 12.0')
        self.nsm = self.attr(16)
        ctx = ptr()
        c('cuDevicePrimaryCtxRetain',ref(ctx),0)
        stack.callback(c,'cuDevicePrimaryCtxRelease_v2',0)
        c('cuCtxSetCurrent',ctx)
        low,high = i32(),i32()
        c('cuCtxGetStreamPriorityRange',ref(low),ref(high))
        self.stream,self.start,self.end = ptr(),ptr(),ptr()
        c('cuStreamCreateWithPriority',ref(self.stream),1,low)
        stack.callback(c,'cuStreamDestroy_v2',self.stream)
        for e in (self.start,self.end):
            c('cuEventCreate',ref(e),0)
            stack.callback(c,'cuEventDestroy_v2',e)
        self.out = u64()
        size = self.nsm*12*THREADS*16*8
        c('cuMemAlloc_v2',ref(self.out),ct.c_size_t(size))
        stack.callback(c,'cuMemFree_v2',self.out)
        self.buf = ct.create_string_buffer(size)
        self.stamps = u64()
        c('cuMemAlloc_v2',ref(self.stamps),ct.c_size_t(self.nsm*12*16))
        stack.callback(c,'cuMemFree_v2',self.stamps)

    def attr(self,n):
        x = i32()
        self.call('cuDeviceGetAttribute',ref(x),n,0)
        return x.value

    def compile(self,stack,sp,chains,fmt):
        return self.jit(stack,source(sp,chains,fmt))

    def jit(self,stack,ptx):
        image = ct.create_string_buffer(ptx)
        log = ct.create_string_buffer(4096)
        module,func=ptr(),ptr()
        opts=(i32*2)(5,6)
        values=(ptr*2)(ct.addressof(log),len(log))
        try:
            self.call('cuModuleLoadDataEx',ref(module),image,2,opts,values)
        except Exception:
            print(log.value.decode(errors='replace')[:420])
            raise
        stack.callback(self.call,'cuModuleUnload',module)
        self.call('cuModuleGetFunction',ref(func),module,b'probe')
        return func

    def run(self,func,sp,chains,fmt,blocks,rounds,mode=0):
        if not (1 <= blocks <= self.nsm*12 and 1 <= rounds <= 1024
                and chains in (1,2,4,8) and mode in (0,1,2,3)):
            raise ValueError('Launch outside probe bounds')
        # e2m1 0x2 = 1, 0x4 = 2. For tests 1/2, two pairs of 1 and two of 2.
        a = 0x22222222
        b = 0x44442222 if mode in (1,2) else 0x22222222
        meta = 0xeeeeeeee if mode==2 else 0x44444444
        one,half = (0x38383838,0x30303030) if fmt=='ue4m3' else (0x7f7f7f7f,0x7e7e7e7e)
        terms = 64
        if mode in (1,2):
            terms = (64 if mode==1 else 128) if sp else 96
        if mode==3:
            terms = 32
        args = [self.out, u32(rounds), u32(a), u32(b), u32(half if mode==3 else one), u32(one), u32(meta)]
        args.append(self.stamps)
        argv = (ptr*len(args))(*(ct.addressof(x) for x in args))
        n = blocks*THREADS
        sz = ct.c_size_t(n*chains*16)
        c = self.call
        # Seed buffer with NaNs before every launch to catch missing stores.
        c('cuMemsetD8Async',self.out,255,sz,self.stream)
        c('cuMemsetD8Async',self.stamps,0,ct.c_size_t(blocks*16),self.stream)
        c('cuEventRecord',self.start,self.stream)
        c('cuLaunchKernel',func,blocks,1,1,THREADS,1,1,0,self.stream,argv,None)
        c('cuEventRecord',self.end,self.stream)
        c('cuEventSynchronize',self.end)
        ms = ct.c_float()
        c('cuEventElapsedTime',ref(ms),self.start,self.end)
        if not 0 < ms.value < 100:
            raise RuntimeError(f'Unexpected event interval {ms.value} ms')
        c('cuMemcpyDtoH_v2',self.buf,self.out,sz)
        count = chains*4
        expected = tuple(terms*(rounds*UNROLL//chains)+j for j in range(count))
        if self.buf[:sz.value] != struct.pack(f'<{count}f',*expected)*n:
            observed = struct.unpack_from(f'<{count}f',self.buf)
            raise RuntimeError(f'Validation failure mode={mode} {expected[:4]=} {observed[:4]=}')
        ops = (n//32)*rounds*UNROLL*2*16*8*(128 if sp else 64)
        ts = (u64*(2*blocks))()
        c('cuMemcpyDtoH_v2',ts,self.stamps,ct.c_size_t(blocks*16))
        if not all(0 < x <= y for x,y in zip(ts[::2],ts[1::2])):
            raise RuntimeError('Invalid timestamp')
        span = (max(ts[1::2])-min(ts[::2]))/1e6
        if blocks>=self.nsm and not 0 < span <= ms.value + 0.01:
            raise RuntimeError(f'Inconsistent GPU clocks: {span} ms vs {ms.value} ms')
        return dict(ms=ms.value, effective_TOPS=ops/(ms.value*1e9), ops=ops,
                    block_span_ms=span, block_span_TOPS=ops/(span*1e9) if span else None)


def schedule(test):
    # Each tuple = sparse, accumulator chains, format, blocks per SM, loop rounds, data mode.
    if test == 'repeat':
        return [(True,4,'ue4m3',4,256,0)] * 30
    if test == 'duration':
        return [(True,4,'ue4m3',4,r,i%4) for i in range(8)
                for r in (64,128,256,512,1024)]
    if test == 'compare':
        return [(s,c,f,4,256,i%4) for i in range(4)
                for s,c,f in [(False,4,'ue4m3'), (True,2,'ue4m3'), (True,4,'ue4m3'),
                              (True,8,'ue4m3'), (True,4,'mx'), (True,4,'ue8m0')]]
    raise ValueError(test)


def report(rows):
    groups={}
    for r in rows:
        k = (r['sparse'],r['chains'],r['fmt'],r['blocks_per_sm'],r['rounds'])
        groups.setdefault(k,[]).append(r)
    for k,g in groups.items():
        t = [r['effective_TOPS'] for r in g]
        print(k,'n',len(t),'min/median/max',*[round(v,2) for v in (min(t),statistics.median(t),max(t))],
              '>=3352',sum(v>=3352 for v in t),'aggregate',round(sum(r['ops'] for r in g)/sum(r['ms'] for r in g)/1e9,2))
    print('Event time total (ms)',round(sum(r['ms'] for r in rows),4))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('test',choices=['repeat','duration','compare'])
    p.add_argument('output',type=Path)
    p.add_argument('--standalone',action='store_true',help='For machines without the local Pearl miner only')
    a = p.parse_args()
    if a.output.exists():
        raise FileExistsError(a.output)
    init = None if a.standalone else health()
    print('Preflight',gpu(),init,flush=True)
    checks,rows=[],[]
    def check(full):
        if not a.standalone:
            now=health()
            if (now['uptime_s'] < init['uptime_s'] or now['invalid']>init['invalid']
                    or now['accepted']<init['accepted']):
                raise RuntimeError('Miner state changed')
        if full:
            checks.append(dict(completed=len(rows),**gpu()))
    with ExitStack() as es:
        dev = Device(es)
        kernels = {}
        for sp,chains,fmt,bpsm,rounds,mode in schedule(a.test):
            check(len(rows)%5 == 0)
            key = (sp,chains,fmt)
            if key not in kernels:
                kernels[key]=dev.compile(es,*key)
                for m in range(4):
                    dev.run(kernels[key],*key,2,1,m)
                time.sleep(0.15)
            rec=dev.run(kernels[key],*key,dev.nsm*bpsm,rounds,mode)
            rec.update(sparse=sp,chains=chains,fmt=fmt,blocks_per_sm=bpsm,rounds=rounds,mode=mode)
            rows.append(rec)
            if rec['ms']>12 or sum(x['ms'] for x in rows)>85:
                raise RuntimeError('Event interval budget exceeded')
            time.sleep(0.33)
        check(True)
    print('Postflight',gpu(),None if a.standalone else health(),flush=True)
    report(rows)
    data = dict(test=a.test,SMs=dev.nsm,threads=THREADS,unroll=UNROLL,
                miner_monitored=not a.standalone,checks=checks,rows=rows)
    with a.output.open('x',encoding='utf-8') as h:
        json.dump(data,h,indent=2)


if __name__ == '__main__':
    main()

