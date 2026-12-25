"""SM120a K780 progress checks. Windows, NVRTC 13.2, test workloads only.
Compile by default. Explicit --device requires a previously idle card at 400 W.
No device settings, external data, network, job or share logic.
"""
from pathlib import Path
from contextlib import ExitStack
from itertools import permutations
import argparse, base64, ctypes as C, gzip, json, os, random, re, subprocess, tempfile, time
import numpy as np
import k780_tailstudy as t
from k780_tailstudy import d, digest, check, read, build_one, trace, verify_guards
from k780_handoff import h, N, NT

HASH={6:'5acdafda2ff3fd1c0b0e722ec0f30e1b71d3891cec2061582515a7bc6f808e08',
      8:'2dd9a70f30d07de48b998d6e26cff2f30f831cac01eb45dd5ae2fd90b098a683',
      10:'1c17fcf1d3d383710f2d1ba376a6919c02b0af79cb8213d38bd543d8426f32e0'}
BAR='      asm volatile("bar.sync 0;" ::: "memory");'
INTERNAL=r'''      {
        unsigned pre,post;
        asm volatile("mov.u32 %0, %%globaltimer_lo;\n\tbar.sync 0;\n\tmov.u32 %1, %%globaltimer_lo;"
                     : "=r"(pre),"=r"(post) :: "memory");
        const unsigned *at = p.key + 2*((tile*8+threadIdx.x/32)*S+s);
        asm volatile("{.reg .pred z; setp.eq.u32 z,%3,0; @z st.global.v2.u32 [%0], {%1,%2};}"
           :: "l"(at),"r"(pre),"r"(post),"r"(threadIdx.x%32):"memory");
      }'''
SEEDS=(733133,733171)
EARLY=(28,32,34)
LATE=(1,3,5)
SCANS=('upstream',)+tuple('at'+str(k) for k in EARLY+tuple(35+i for i in LATE))
CONFIRM=tuple(range(735101,735133,2))

def variant(q,tag):
    check(q.count(BAR)==1 and 'p.key' not in q,'matrix step')
    if tag=='upstream':return q
    if tag.startswith('safe'):
        mask='ldp((s + 4) & (S - 1))'
        check(q.count(mask)==1,'prefetch anchor')
        corrected=q.replace(mask,'ldp(s + 4 < S ? s + 4 : s + 4 - S)')
        if tag=='safeBase':return corrected
        if tag=='safeWatch':return trace(corrected,16)
        if tag=='safeDense':return trace(corrected,16).replace(BAR,INTERNAL)
        raise ValueError(tag)
    if tag=='dense':return trace(q,16).replace(BAR,INTERNAL)
    # K780 pipeline. The last shared-stage store is at pp=27. None of
    # the next stage's shared loads can be moved ahead of the barrier.
    k=int(tag[2:])
    check('#define K780_P5 27' in q and 'MI = WM / 16' in q and 'WM = 80' in q,'fixed layout')
    if k in EARLY:
        u='        mma(acc[i][j], af[Q][i], bf[j]);'
        check(q.count(u)==1,'early anchor')
        return q.replace(BAR,'').replace(u,'        if (pp == '+str(k)+') asm volatile("bar.sync 0;" ::: "memory");\n'+u)
    count=k-35
    check(count in LATE,'late placement')
    i=q.index('        if (FZ)',q.index(BAR))
    j=q.index('        if (doLoad)',i)
    part=q[i:j]
    check('mma(acc[i][NJ - 1]' in part,'deferred MMA')
    return (q[:i].replace(BAR,'#pragma unroll\n      for(int i=0;i<'+str(count)+';i++){\n'+part+
                           '      }\n'+BAR)+'        if(i>='+str(count)+'){\n'+part+'        }\n'+q[j:])

def prepare(src,dll,folder,dump):
    prefix,images=t.prepare(src,dll,folder)
    old=read('k780_exit.json.gz')
    check(digest(prefix[0])==old['prefix'],'prefix')
    q,nt,sh=d.render(d.upstream(src),'upstream',None)
    audit={}
    with os.add_dll_directory(str(dll.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        lib=C.CDLL(str(dll.resolve()))
        for tag in ('dense','safeBase','safeWatch','safeDense')+SCANS:
            source=variant(q,tag)
            cub,m=build_one(lib,source,nt,sh,no_cache=True)
            if tag=='upstream':check(cub==images[tag][0],'baseline')
            f=Path(tmp)/(tag+'.cubin')
            f.write_bytes(cub)
            sass=subprocess.check_output([str(dump.resolve()),'--dump-sass',str(f)],text=True,timeout=20)
            lines=[s.split('/*')[1].split('*/')[-1].strip() for s in sass.splitlines()
                   if re.match(r'\s*/\*[0-9A-Fa-f]+\*/',s)]
            ops=[s.split() for s in lines if s]
            m['sass']={v:sum(any(w.split('.')[0]==v for w in words) for words in ops)
                       for v in ('IMMA','BAR','STG','LDL','STL')}
            m['sass']['timer']=sum('GLOBALTIMER' in line.upper() for line in lines)
            m['sass']['brackets']=sum('GLOBALTIMER' in lines[i-1].upper() and 'BAR.SYNC' in lines[i]
                                and 'GLOBALTIMER' in lines[i+1].upper() for i in range(1,len(lines)-1))
            print(tag,m['regs'],m['stores'],m['sass'],flush=True)
            images[tag]=(cub,m)
            audit[tag]=m
    return prefix,images,audit

def plan(seed):
    rng=random.Random(seed)
    cells=[(n,p,u) for n in HASH for p,u in
           [('scalar',1600)]+[(p,u) for p in ['int8','fp4'] for u in [1400,1600,1800]]]
    for i in range(10):
        rng.shuffle(cells)
        for n,p,u in cells:
            flags=[0,1]*85
            rng.shuffle(flags)
            order=rng.randrange(2)
            for inv in (0,1):
                mask=np.array([v^inv for v in flags],np.uint32)
                for dense in (order^inv,1^order^inv):
                    yield i,n,p,u,inv,dense,mask

def pack(a):return base64.b64encode(np.ascontiguousarray(a,dtype='<u4').tobytes()).decode('ascii')

def intervals(b):
    # Any common subinterval without a coarse marker is inside this span.
    a,c=b[:,0].max(),b[:,-1].min()
    p=np.unique(b[(b>=a)&(b<=c)])
    return p[:-1],p[1:]

def detail(b,inner):
    # Timestamp low halves are relative to the first coarse stamp, modulo 2**32.
    # Duplicate timestamps are valid. Save all fine samples in every SM segment
    # containing a >300 us common gap. Summaries cover all steps, not just gaps.
    m=len(b[0])-1
    check(inner.shape==(N,8,m*64,2),'fine trace shape')
    check(np.all(inner[:,:,:,1]!=0),'post timestamp or token mismatch')
    b0=np.uint32(int(b.min())&0xffffffff)
    u=inner-b0
    times=b-b.min()
    check(int(u.max())<=times.max()+256,'fine timestamp bounds')
    z=u.reshape(N,8,m,128)
    check(np.all(z[:,:,:,0].astype(np.int64)>=times[:,None,:-1]-256) and
          np.all(z[:,:,:,-1].astype(np.int64)<=times[:,None,1:]+256),'segment bounds')
    # Track inversions explicitly. Never reorder the 8 warps into a single
    # synthetic warp when measuring a local wait.
    wait=(u[:,:,:,1]-u[:,:,:,0]).view(np.int32)
    body=(u[:,:,1:,0]-u[:,:,:-1,1]).view(np.int32)
    check(min(int(wait.min()),int(body.min()))>=-256,'local clock reversal')
    skew=u[:,:,:,0].max(1).astype(np.int64)-u[:,:,:,0].min(1)
    late=u[:,:,:,1].min(1).astype(np.int64)-u[:,:,:,0].max(1)
    def describe(x):
        return [int(x.min()),int(x.max()),int(x.sum(dtype=np.int64)),
                int(np.count_nonzero(x>100000)),int(np.count_nonzero(x>400000))]
    l,r=intervals(times)
    snapshots=[]
    for left,right in zip(l[r-l>300000],r[r-l>300000]):
        col=(times<=left).sum(1)-1
        check(np.all((col>=0)&(col<m)) and np.all(times[np.arange(N),col+1]>=right),'bracket')
        frag=z[np.arange(N),:,col,:]
        check(frag.shape==(N,8,128),'all warps')
        # Preserve exact low-half timestamps as differences along each warp.
        encoded=frag.copy()
        encoded[:,:,1:]=np.diff(frag,axis=2)
        snapshots.append([int(left),int(right),pack(encoded)])
    return dict(wait=describe(wait),body=describe(body),skew=describe(skew),release=describe(late),
                snapshots=snapshots)

def diagnostic(dev,es,meter,prefix,images):
    c=dev.call
    baseline=d.Loop(dev,es,*images['upstream'])
    variants=[d.Loop(dev,es,*images[k]) for k in ('watch16','dense')]
    safe=[d.Loop(dev,es,*images[k]) for k in ('safeBase','safeWatch','safeDense')]
    check(all(v.blocks==N and v.nt==NT for v in variants+safe),'geometry')
    middle=d.ptr()
    c('cuEventCreate',d.ref(middle),0)
    es.callback(c,'cuEventDestroy_v2',middle)
    def elapsed(u,v):
        ms=C.c_float()
        c('cuEventElapsedTime',d.ref(ms),u,v)
        check(0<ms.value<550,'event duration')
        return round(ms.value*1e6)
    sh=65536
    f=dev.jit(es,prefix[0])
    c('cuFuncSetAttribute',f,8,sh)
    active=d.i32()
    c('cuOccupancyMaxActiveBlocksPerMultiprocessor',d.ref(active),f,NT,C.c_size_t(sh))
    check(active.value==1 and dev.nsm==N,'CTA geometry')
    ctrl=np.empty((N,4),np.uint32)
    timestamps=np.empty((N,h.SAMPLES,2),np.uint64)
    tape=d.memory(dev,es,timestamps.nbytes)
    maskdev=d.memory(dev,es,N*4)
    sets={}
    geometry={}
    for n in HASH:
        data=d.Data(dev,es,N,2048*n,81131,'greedy')
        verify=verify_guards(dev,es,data)
        data.clear()
        baseline.run(data)
        legacy=data.read().copy()
        check(digest(legacy)==HASH[n],'published baseline output')
        exact=data.reference()
        old=data.offsets
        blocks=np.arange(data.k//32)
        mapped=blocks&(len(blocks)-1)
        try:
            data.offsets=old.reshape(-1,32,2,2)[mapped].reshape(-1,2,2)
            predicted=data.reference()
        finally:data.offsets=old
        check(np.array_equal(legacy[0,:,0,:],predicted),'original mapping prediction')
        data.clear()
        safe[0].run(data)
        expected=verify().copy()
        check(np.array_equal(exact,expected[0,:,0,:]),'independent CPU reference')
        mism=int(np.count_nonzero(legacy!=expected))
        bad=int(np.count_nonzero(legacy[0,:,0,:]!=exact))
        check((n==8 and mism==bad==0) or (n!=8 and mism>0 and bad>0),'shape control')
        geometry[n]=dict(original=digest(legacy),correct=digest(expected),diff=mism,probe_diff=bad,
                         reference=digest(exact),masked=digest(predicted),unique=len(set(mapped.tolist())))
        print('geometry',n,bad,mism,flush=True)
        coarse=np.empty(N*(n+1)*2+2048,np.uint64)
        fine=np.empty(N*8*n*64*2+4096,np.uint32)
        raw=d.memory(dev,es,coarse.nbytes)
        aux=d.memory(dev,es,fine.nbytes)
        data.p.count=raw.value+8192
        data.p.key=aux.value+8192
        sets[n]=(data,verify,expected,coarse,fine,raw,aux)
    def one(n,prime,us,mask,dense,bad=False):
        data,verify,expected,coarse,fine,raw,aux=sets[n]
        watch=variants[dense] if n==8 else safe[dense+1]
        data.clear()
        c('cuMemcpyHtoD_v2',maskdev,d.ptr(mask.ctypes.data),C.c_size_t(mask.nbytes))
        buffers=[(dev.out,ctrl),(tape,timestamps),(raw,coarse)]
        if dense:buffers.append((aux,fine))
        for p,b in buffers:
            c('cuMemsetD8Async',p,0x97,C.c_size_t(b.nbytes),dev.stream)
        values=(h.MODES.index(prime),0,us*1000,h.A,h.B,0x22222222,0x3c003c00,0x44444444,0x38383838)
        args=[dev.out,tape,maskdev]+[d.u32(i) for i in values]+[C.c_float(0 if bad else 1),d.u32(bad)]
        argv=(d.ptr*len(args))(*(C.addressof(k) for k in args))
        c('cuEventRecord',dev.start,dev.stream)
        c('cuLaunchKernel',f,N,1,1,NT,1,1,sh,dev.stream,argv,None)
        c('cuEventRecord',middle,dev.stream)
        c('cuLaunchKernel',watch.func,N,1,1,NT,1,1,watch.sh,dev.stream,data.argv,None)
        c('cuEventRecord',dev.end,dev.stream)
        c('cuEventSynchronize',dev.end)
        times=[elapsed(x,y) for x,y in [(dev.start,middle),(middle,dev.end),(dev.start,dev.end)]]
        check(abs(times[0]+times[1]-times[2])<16,'event sum')
        for p,b in buffers:
            c('cuMemcpyDtoH_v2',d.ptr(b.ctypes.data),p,C.c_size_t(b.nbytes))
        verify(expected)
        check((ctrl[:,0]==(0 if bad else NT)).all(),'arithmetic control')
        check((ctrl[:,1]>0).all() and (ctrl[:,1]<112).all(),'duration')
        check(np.all(timestamps[:,2:]==0x9797979797979797),'extra iteration')
        for a in [coarse]+([fine] if dense else []):
            check(np.all(a.view(np.uint8)[:8192]==151) and np.all(a.view(np.uint8)[-8192:]==151),'guard')
        prior=timestamps[:,:2,:]
        probe=coarse[1024:-1024].reshape(N,n+1,2)
        for record in (prior,probe):
            sm=record[:,:,1]>>32
            check((sm==sm[:,:1]).all() and set(sm[:,0])==set(range(N)),'SM movement')
        i=np.argsort(ctrl[:,3])
        j=np.argsort(probe[:,0,1]>>32)
        check((ctrl[i,2]==mask).all() and (ctrl[:,3]==prior[:,0,1]>>32).all(),'group')
        a=prior[i,:,0].astype(np.int64)
        b=probe[j,:,0].astype(np.int64)
        check((a[:,1]-a[:,0]>=us*1000).all() and b.min()>=a.max() and np.diff(b,axis=1).min()>0,'times')
        check(0<b.max()-b.min()<2**31,'timeline')
        extra=detail(b,fine[2048:-2048].reshape(N,8,n*64,2)[j]) if dense else None
        return dict(events=times,pass_lanes=int(ctrl[:,0].sum()),coarse=pack(b-b.min()),detail=extra,**meter.sample())
    result=dict(negative=[],rows=[],geometry=geometry)
    for name in h.MODES:
        for dense in (0,1):
            item=one(8,name,320,np.arange(N,dtype=np.uint32)%2,dense,True)
            result['negative'].append(item['pass_lanes'])
    print('timing controls OK',flush=True)
    deadline=time.perf_counter()+126
    for seed in SEEDS:
        for i,n,p,u,inv,dense,mask in plan(seed):
            check(time.perf_counter()<deadline,'timing budget')
            time.sleep(.004)
            item=one(n,p,u,mask,dense)
            result['rows'].append(dict(seed=seed,rep=i,n=n,prime=p,us=u,inv=inv,dense=dense,**item))
            if len(result['rows'])%420==0:print('timings',len(result['rows']),flush=True)
    return result

def matrix_pass(dev,es,meter,images):
    # A single winner, frozen before testing the independent inputs.
    loops={tag:d.Loop(dev,es,*images[tag]) for tag in SCANS}
    check(all(v.blocks==170 for v in loops.values()),'geometry')
    deadline=time.perf_counter()+92
    def batch(seed,seq):
        with ExitStack() as sub:
            data=d.Data(dev,sub,1360,65536,seed,'greedy')
            verify=verify_guards(dev,sub,data)
            data.clear()
            loops['upstream'].run(data)
            target=verify().copy()
            for tag in sorted(set(seq)):
                data.clear()
                loops[tag].run(data)
                verify(target)
                meter.sample()
            rows=[]
            for tag in seq:
                check(time.perf_counter()<deadline,'matrix budget')
                data.clear()
                t0=time.perf_counter()
                ms=loops[tag].run(data,8)
                wall=time.perf_counter()-t0
                verify(target)
                rows.append(dict(tag=tag,ms=ms,wall=wall,**meter.sample()))
            return dict(seed=seed,rows=rows,trace=digest(target),ops=data.ops,n=8)
    rng=random.Random(737137)
    screen=[]
    # Each of seven placements appears once per position in each Latin cycle.
    for cy in range(2):
        seq=list(SCANS)
        rng.shuffle(seq)
        for i in range(7):
            screen.append(batch(735001+7*cy+i,seq[i:]+seq[:i]))
    score={tag:sum(x['ms'] for b in screen for x in b['rows'] if x['tag']==tag) for tag in SCANS}
    winner=min(SCANS[1:],key=score.get)
    print('selection',winner,flush=True)
    fresh=[]
    for i,seed in enumerate(CONFIRM):
        a=['upstream',winner]
        if i%2:a.reverse()
        fresh.append(batch(seed,a+a[::-1]+a[::-1]+a))
    return dict(screen=screen,winner=winner,confirm=fresh)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','nvrtc','inputs','cuobjdump'):p.add_argument(k,type=Path)
    p.add_argument('--device',type=Path)
    p.add_argument('--timing-only',action='store_true')
    p.add_argument('--matrix-only',action='store_true')
    a=p.parse_args()
    check(not (a.matrix_only and a.timing_only),'mode')
    check(not a.device or not a.device.exists(),'fresh file')
    prefix,images,audit=prepare(a.source,a.nvrtc,a.inputs,a.cuobjdump)
    check(all(m['sass']['IMMA']==480 for m in audit.values()),'mma count')
    check(all(audit[k]['sass']['brackets']==12 for k in ('dense','safeDense')),'timer locations')
    if not a.device:return
    info=d.gpu()
    check(info['driver']=='595.79' and info['gpu']=='NVIDIA GeForce RTX 5090 D v2','device')
    out=dict(gpu=info['gpu'],driver=info['driver'],prefix=digest(prefix[0]),profiles=audit,
             coarse=digest(images['watch16'][0]))
    with ExitStack() as es:
        meter=d.Meter(es)
        out['idle']=d.wait_idle(meter,110)
        dev=d.Device(es)
        check(dev.nsm==N,'SM count')
        if not a.matrix_only:
            with ExitStack() as sub:out['timing']=diagnostic(dev,sub,meter,prefix,images)
        if not a.timing_only:
            with ExitStack() as sub:out['matrix']=matrix_pass(dev,sub,meter,images)
        out['last']=meter.sample()
    print('GPU DONE',flush=True)
    with a.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(out,allow_nan=False,separators=(',',':')).encode(),compresslevel=2,mtime=0))

if __name__=='__main__':main()
