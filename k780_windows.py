"""Time-resolved single-CTA register arithmetic control. No proof or miner interface.
One long loop is measured either whole or with 32 back-to-back segments.
"""
import k780_device as d
from k780_scale import timed
from k780_fixed import Path,digest,random,argparse,ExitStack,check
import ctypes as C,json,gzip

def render(mode,parts):
    src,a,b=timed(mode)
    s=src.decode('ascii')
    # One timestamp and physical SM ID per boundary. Add CTA barriers before
    # and after each reading to prevent a worker from starting the next segment early.
    s=s.replace('mul.wide.u32 offset,block,48;',f'mul.wide.u32 offset,block,{16*(parts+1)};')
    s=s.replace('.reg .u64 c0,c1;','.reg .u64 c0,c1,sm64;\n.reg .u32 outer,inner;')
    pre=s.index('mov.u32 sid0,%smid;')
    body=s[s.index('loop:\n'):s.index('sub.u32 i,i,1;')]
    assert len(body.splitlines())==33
    stamp="""mov.u32 sid0,%smid;
cvt.u64.u32 sm64,sid0;
mov.u64 begin,%globaltimer;
@leader st.global.v2.u64 [logaddr],{begin,sm64};
add.u64 logaddr,logaddr,16;
bar.sync 0;
"""
    loop=(f'mov.u32 outer,{parts};\nshr.u32 inner,i,{parts.bit_length()-1};\n'+stamp+
          'part:\nmov.u32 i,inner;\n'+body+
          'sub.u32 i,i,1;\nsetp.ne.u32 more,i,0;\n@more bra loop;\nbar.sync 0;\n'+stamp+
          'sub.u32 outer,outer,1;\nsetp.ne.u32 more,outer,0;\n@more bra part;\n')
    check(parts in (1,16,32,64) and 'mul.wide.u32 offset,block,48;' not in s,'granularity')
    return (s[:pre]+loop+s[s.index('setp.ne.u32 bad,0,0;'):]).encode('ascii'),a,b

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true',required=True)
    p.add_argument('--shared',action='store_true',help='explicitly allow concurrent workloads')
    p.add_argument('--repeat-controls',action='store_true',help='16 and 64 intervals, 4x longer scalar control')
    a=p.parse_args()
    parts_list=(16,64) if a.repeat_controls else (1,32)
    check(not a.output.exists(),'fresh output required')
    with ExitStack() as es:
        info=d.gpu()
        dev=d.Device(es)
        meter=d.Meter(es)
        n=dev.nsm
        check(n==170,'target specific')
        first=meter.sample() if a.shared else d.wait_idle(meter,20)
        result=dict(mode='shared' if a.shared else 'idle',gpu=info['gpu'],driver=info['driver'],SMs=n,
                    pre=first,shmem=65536,ptx={},rows=[])
        sh=65536
        c=dev.call
        store=d.memory(dev,es,n*16*(max(parts_list)+1))
        host=(d.u64*(n*2*(max(parts_list)+1)))()
        funcs={}
        for mode in ('u8mix','fp4sp','ffma'):
            for parts in parts_list:
                src,x,y=render(mode,parts)
                result['ptx'][mode+str(parts)]=digest(src)
                fn=dev.jit(es,src)
                c('cuFuncSetAttribute',fn,8,sh)
                for nt in (256,512):
                    active=d.i32()
                    c('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(active),fn,nt,C.c_size_t(sh))
                    check(active.value==1,'one resident CTA')
                    funcs[mode,parts,nt]=fn,x,y
        def run(mode,parts,nt,negative=False):
            fn,x,y=funcs[mode,parts,nt]
            rounds=(65536 if a.repeat_controls else 16384) if mode=='ffma' else 4096
            ops=rounds*d.UNROLL*(nt//32)*{'ffma':64,'u8mix':8192,'fp4sp':32768}[mode]
            args=[dev.out,d.u32(rounds),d.u32(0 if negative else x),d.u32(y),d.u32(0x38383838),
                  d.u32(0x38383838),d.u32(0x44444444),store]
            argv=(d.ptr*len(args))(*(C.addressof(v) for v in args))
            grid=2 if negative else n
            size=C.c_size_t(grid*16*(parts+1))
            c('cuMemsetD8Async',store,0,size,dev.stream)
            c('cuMemsetD8Async',dev.out,0,C.c_size_t(4),dev.stream)
            ms=d.interval(dev,fn,grid,nt,sh,argv,1)
            count=d.u32()
            c('cuMemcpyDtoH_v2',d.ref(count),dev.out,C.c_size_t(4))
            check(count.value==(0 if negative else grid*nt),'lane test')
            if negative:return
            c('cuMemcpyDtoH_v2',host,store,size)
            st=2*(parts+1)
            stamps=[host[i*st:(i+1)*st:2] for i in range(n)]
            ids=[host[i*st+1:(i+1)*st:2] for i in range(n)]
            origin=min(x[0] for x in stamps)
            check(origin>0 and all(j>i for v in stamps for i,j in zip(v,v[1:])),'timestamps')
            changed=sum(len(set(q))!=1 for q in ids)
            line=dict(mode=mode,parts=parts,nt=nt,event_ms=ms,ops_block=ops,
                ids=[q[0] for q in ids],moved=changed,ns=[[t-origin for t in q] for q in stamps],**meter.sample())
            if changed:line['all_ids']=ids
            return line
        for key in funcs:
            run(*key,negative=True)
            run(*key)
        result['lane_checks']=True
        rng=random.Random(23321 if a.repeat_controls else 22701)
        for rep in range(9):
            order=list(funcs)
            rng.shuffle(order)
            for key in order:result['rows'].append(dict(rep=rep,**run(*key)))
        result['final']=meter.sample()
        raw=json.dumps(result,separators=(',',':')).encode('ascii')
        if a.repeat_controls:check(a.output.name.endswith('.json.gz'),'use gzip for repeat')
        with a.output.open('xb') as fp:
            fp.write(gzip.compress(raw,compresslevel=4,mtime=0) if a.output.suffix=='.gz' else raw)
        print('finished',len(result['rows']),result['final'])
if __name__=='__main__':main()
