"""SM-count control on one SM120 device. Windows. No frequency, power, or miner changes.
Allocation of 64 KiB per CTA prevents a second resident CTA. The matrix values live in registers.
Each block reports SM ID, raw clock cycles and global-timer timestamps around the arithmetic.
"""
from k780_device import (C,Path,Device,Meter,ExitStack,check,u32,u64,ptr,ref,tested_ptx,
                         interval,statistics,random,UNROLL,gpu,save,argparse,time)
import re
import hashlib

def timed(mode):
    code,a,b,mac=tested_ptx('fp4' if mode=='ffma' else mode,8)
    text=code.decode('ascii')
    if mode=='ffma':
        a=b=0x3f800000
        text=text.replace('mov.u64 begin,%globaltimer;','mov.b32 af,a;\nmov.b32 bf,b;\nmov.u64 begin,%globaltimer;')
        text=text.replace('.reg .f32 f;','.reg .f32 f,af,bf;')
        text=text.replace(f'mul.lo.u32 initial,i,{mac*UNROLL//8};','mul.lo.u32 initial,i,1;')
        begin=text.index('loop:\n')+6
        end=text.index('sub.u32 i,i,1;')
        text=text[:begin]+''.join(f'fma.rn.f32 d{i},af,bf,d{i};\n' for i in range(32))+text[end:]
    text=text.replace('mul.wide.u32 offset,block,16;', 'mul.wide.u32 offset,block,48;')
    text=text.replace('.reg .u32 i, t, block, nt;', '''.reg .u32 i, t, block, nt, sid0, sid1;
.reg .u64 c0,c1;''')
    text=text.replace('mov.u64 begin,%globaltimer;\nbar.sync 0;', '''bar.sync 0;
mov.u32 sid0,%smid;
mov.u64 begin,%globaltimer;
mov.u64 c0,%clock64;''')
    text=text.replace('setp.ne.u32 bad,0,0;','''bar.sync 0;
mov.u64 c1,%clock64;
mov.u64 finish,%globaltimer;
mov.u32 sid1,%smid;
@leader st.global.v2.u64 [logaddr],{begin,finish};
@leader st.global.v2.u64 [logaddr+16],{c0,c1};
@leader st.global.v2.u32 [logaddr+32],{sid0,sid1};
setp.ne.u32 bad,0,0;''')
    check(text.count('%clock64')==2 and text.count('%smid')==2,'timestamp generation')
    return text.encode('ascii'),a,b

def test(d,es,fn,mode,nt,rounds=None):
    check(nt in (256,512),'block size')
    code,a,b=timed(mode)
    func=d.jit(es,code)
    sh=65536
    d.call('cuFuncSetAttribute',func,8,sh)
    active=C.c_int()
    d.call('cuOccupancyMaxActiveBlocksPerMultiprocessor',ref(active),func,nt,C.c_size_t(sh))
    check(active.value==1,'need single-CTA residency')
    if rounds is None:rounds=4096 if mode!='ffma' else 16384
    check(1<=rounds<=(16384 if mode=='ffma' else 4096),'rounds')
    args=[d.out,u32(rounds),u32(a),u32(b),u32(0x38383838),u32(0x38383838),u32(0x44444444),d.stamps]
    argv=(ptr*len(args))(*(C.addressof(x) for x in args))
    ops=rounds*UNROLL*(nt//32)*{'u8mix':8192,'fp4sp':32768,'ffma':64}[mode]
    buf=(u64*(6*d.nsm))()
    c=d.call
    def run(n,negative=False):
        check(1<=n<=d.nsm,'grid bounds')
        args[2].value=0 if negative else a
        c('cuMemsetD8Async',d.out,0,C.c_size_t(4),d.stream)
        c('cuMemsetD8Async',d.stamps,0,C.c_size_t(n*48),d.stream)
        ms=interval(d,func,n,nt,sh,argv,1)
        total=u32()
        c('cuMemcpyDtoH_v2',ref(total),d.out,C.c_size_t(4))
        check(total.value==(0 if negative else nt*n),'lane mismatch')
        c('cuMemcpyDtoH_v2',buf,d.stamps,C.c_size_t(n*48))
        rows=[]
        for i in range(n):
            start,end,c0,c1,sids,_=buf[i*6:i*6+6]
            check(0<start<end and c1>c0,'incomplete timing')
            rows.append((start,end,c1-c0,sids&0xffffffff,sids>>32))
        origin=min(x[0] for x in rows)
        ticks=[x[2] for x in rows]
        length=[x[1]-x[0] for x in rows]
        unique=len(set(x[3] for x in rows))
        moved=sum(x[3]!=x[4] for x in rows)
        overlap=min(x[1] for x in rows)-max(x[0] for x in rows)
        med=statistics.median
        return dict(mode=mode,nt=nt,blocks=n,distinct=unique,moved=moved,common_ns=overlap,
                    ms=ms,ops_block=ops,event_T=n*ops/(ms*1e9),
                    SM_ops_per_cycle=ops/med(ticks),clock_from_timers_MHz=med([1000*t/l for t,l in zip(ticks,length)]),
                    span_T=n*ops/((max(x[1] for x in rows)-origin)*1000),
                    timing=[[s-origin,e-origin,t,x,y] for s,e,t,x,y in rows])
    def batch(n,count):
        check(1<=n<=d.nsm and 1<=count<=16,'batch bounds')
        args[2].value=a
        c('cuMemsetD8Async',d.out,0,C.c_size_t(4),d.stream)
        ms=interval(d,func,n,nt,sh,argv,count)
        total=u32()
        c('cuMemcpyDtoH_v2',ref(total),d.out,C.c_size_t(4))
        check(total.value==nt*n*count,'batch lane mismatch')
        return ms
    run.batch=batch
    run.ops=ops
    run(2,True)
    run(d.nsm)
    fn[mode,nt]=run
    return hashlib.sha256(code).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true',required=True)
    p.add_argument('--repeats',type=int,choices=range(3,20),default=9)
    a=p.parse_args()
    check(not a.output.exists() and not a.output.with_suffix('.partial').exists(),'fresh output required')
    info=gpu()
    with ExitStack() as es:
        d=Device(es)
        check(d.nsm==170,'expected 170 SMs')
        m=Meter(es)
        print('preflight',m.sample(),flush=True)
        fn={}
        digests={}
        for mode in ('u8mix','fp4sp','ffma'):
            for nt in (256,512): digests[mode+str(nt)]=test(d,es,fn,mode,nt)
        order=[(m,n,b) for m,n in fn for b in (17,34,51,68,85,102,119,136,153,170)]
        log=[]
        rng=random.Random(921)
        for repeat in range(a.repeats):
            rng.shuffle(order)
            for mode,nt,blocks in order:
                row=fn[mode,nt](blocks)
                row.update(repeat=repeat,**m.sample())
                log.append(row)
        out=dict(gpu=info['gpu'],driver=info['driver'],SMs=d.nsm,shmem=65536,ptx_sha256=digests,
                 timing_columns=['start_ns','end_ns','cycles','start_SM','end_SM'],rows=log)
        # Raw CTA timestamps are relative to the earliest block in each invocation.
        import json
        with a.output.open('x',encoding='ascii') as f: json.dump(out,f,separators=(',',':'))
        for mode,nt,blocks in sorted(order):
            z=[x for x in log if (x['mode'],x['nt'],x['blocks'])==(mode,nt,blocks)
               and x['distinct']==blocks and not x['moved'] and x['common_ns']>0]
            print(mode,nt,blocks,len(z),*[round(statistics.median(x[k] for x in z),2)
                  for k in ['event_T','span_T','SM_ops_per_cycle','clock_from_timers_MHz']] if z else [])
if __name__=='__main__':main()
