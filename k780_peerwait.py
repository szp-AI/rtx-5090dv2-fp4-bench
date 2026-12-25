"""Peer-dependent timestamps and an independent full-size K780 index comparison.
Compile by default. --device only on an idle card with an existing 400 W cap.
"""
import k780_progress as p
from k780_progress import (N, verify_guards, argparse, C, d, digest, check, Path, read, os, ExitStack,
                         build_one, json, gzip, permutations, random, subprocess, tempfile, re, time)

# A 64-byte ping-pong table per CTA. Lane zero writes its warp's step token.
# All lanes read the next warp's token after the barrier. Only a correct token
# keeps the timestamp in the output. The compiler may realize this with
# a conditional select. Check the actual machine instruction order below.
HAND=r'''      {
        unsigned pre,post;
        const unsigned w=threadIdx.x/32, peer=(w+1)&7;
        const unsigned block=sa(sm+SHARED)+(s&1)*32;
        asm volatile(
          "{ .reg .pred writer,ok; .reg .u32 stamp,got;\n"
          "setp.eq.u32 writer,%2,0;\n"
          "mov.u32 stamp,%%globaltimer_lo;\n"
          "@writer st.volatile.shared.u32 [%3],%4;\n"
          "bar.sync 0;\n"
          "ld.volatile.shared.u32 got,[%5];\n"
          "setp.eq.u32 ok,got,%6;\n"
          "mov.u32 %1,0;\n"
          "@ok mov.u32 %1,%%globaltimer_lo;\n"
          "mov.u32 %0,stamp; }"
          : "=r"(pre),"=r"(post)
          : "r"(threadIdx.x%32),"r"(block+w*4),"r"(s+1+w*65536),
            "r"(block+peer*4),"r"(s+1+peer*65536) : "memory");
        const unsigned *at = p.key + 2*((tile*8+threadIdx.x/32)*S+s);
        asm volatile("{.reg .pred z; setp.eq.u32 z,%3,0; @z st.global.v2.u32 [%0], {%1,%2};}"
           :: "l"(at),"r"(pre),"r"(post),"r"(threadIdx.x%32):"memory");
      }'''
SEEDS=(774101,774169)
TESTS=tuple(range(776011,776043,2))
TAGS=('upstream','safeBase','noWrap')

def code_for(q,tag):
    if tag=='noWrap':
        a='if (pp == PL) prL = ldp((s + 4) & (S - 1));'
        check(q.count(a)==1,'index anchor')
        return q.replace(a,'if (pp == PL && s + 4 < S) prL = ldp(s + 4);')
    src=p.variant(q,tag)
    check(src.count(p.INTERNAL)==1,'timing anchor')
    return src.replace(p.INTERNAL,HAND)

def prepare(src,dll,folder,dump):
    prefix,images,audit=p.prepare(src,dll,folder,dump)
    old=read('k780_progress.json.gz')
    check(all(v['compile_audit']['cubin_sha256']==old['profiles'][k]['compile_audit']['cubin_sha256']
              for k,v in audit.items()),'same starting images')
    q,nt,sh=d.render(d.upstream(src),'upstream',None)
    with os.add_dll_directory(str(dll.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        lib=C.CDLL(str(dll.resolve()))
        for tag in ('noWrap','dense','safeDense'):
            code=code_for(q,tag)
            cub,m=build_one(lib,code,nt,sh+(0 if tag=='noWrap' else 64),no_cache=True)
            f=Path(tmp)/(tag+'.cubin')
            f.write_bytes(cub)
            sass=subprocess.check_output([str(dump.resolve()),'--dump-sass',str(f)],text=True,timeout=20)
            lines=[s.split('/*')[1].split('*/')[-1].strip() for s in sass.splitlines()
                   if re.match(r'\s*/\*[0-9a-fA-F]+\*/',s)]
            m['timer_reads']=[x for x in lines if 'GLOBALTIMER' in x.upper()]
            m['mma']=sum('IMMA.' in k for k in lines)
            m['guarded']=sum('BAR.SYNC' in lines[i-3] and 'LDS ' in lines[i-2] and
                             'ISETP' in lines[i-1] and 'GLOBALTIMER' in lines[i].upper()
                             for i in range(3,len(lines)))
            print(tag,m['regs'],m['stores'],m['mma'],m['guarded'],m['compile_audit']['cubin_sha256'],flush=True)
            check(m['mma']==480 and (tag=='noWrap' or m['guarded']==12),'instruction guard')
            images[tag]=(cub,m)
            audit[tag]=m
    return prefix,images,audit

def full(dev,es,meter,images):
    loops={tag:d.Loop(dev,es,*images[tag]) for tag in TAGS}
    check(all(v.blocks==N for v in loops.values()),'grid')
    deadline=time.perf_counter()+102
    out=[]
    for i,seed in enumerate(TESTS):
        with ExitStack() as sub:
            data=d.Data(dev,sub,1360,65536,seed,'greedy')
            verify=verify_guards(dev,sub,data)
            data.clear()
            loops['upstream'].run(data)
            expected=verify().copy()
            for loop in loops.values():
                data.clear()
                loop.run(data)
                verify(expected)
                meter.sample()
            orders=list(permutations(TAGS))
            random.Random(seed).shuffle(orders)
            rows=[]
            for order in orders:
                for tag in order:
                    check(time.perf_counter()<deadline,'duration')
                    data.clear()
                    start=time.perf_counter()
                    ms=loops[tag].run(data,6)
                    wall=time.perf_counter()-start
                    verify(expected)
                    rows.append(dict(tag=tag,ms=ms,wall=wall,**meter.sample()))
            out.append(dict(seed=seed,rows=rows,n=6,trace=digest(expected),ops=data.ops))
            if i%4==3:print('full-size',i+1,flush=True)
    return out

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ('source','nvrtc','inputs','cuobjdump'):cli.add_argument(k,type=Path)
    cli.add_argument('--device',type=Path)
    a=cli.parse_args()
    check(not a.device or not a.device.exists(),'new name')
    prefix,images,audit=prepare(a.source,a.nvrtc,a.inputs,a.cuobjdump)
    if not a.device:return
    info=d.gpu()
    check(info['driver']=='595.79' and info['gpu']=='NVIDIA GeForce RTX 5090 D v2','device')
    out=dict(gpu=info['gpu'],driver=info['driver'],prefix=digest(prefix[0]),profiles=audit,
             coarse=digest(images['watch16'][0]))
    with ExitStack() as es:
        meter=d.Meter(es)
        out['idle']=d.wait_idle(meter,115)
        dev=d.Device(es)
        check(dev.nsm==N,'SM count')
        old=p.SEEDS
        try:
            p.SEEDS=SEEDS
            with ExitStack() as sub:out['timing']=p.diagnostic(dev,sub,meter,prefix,images)
        finally:p.SEEDS=old
        with a.device.with_suffix('.timing-stage').open('xb') as f:
            f.write(gzip.compress(json.dumps(out,allow_nan=False,separators=(',',':')).encode(),compresslevel=1,mtime=0))
        with ExitStack() as sub:out['matrix']=full(dev,sub,meter,images)
        out['last']=meter.sample()
    print('GPU DONE',flush=True)
    with a.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(out,allow_nan=False,separators=(',',':')).encode(),compresslevel=3,mtime=0))

if __name__=='__main__':main()
