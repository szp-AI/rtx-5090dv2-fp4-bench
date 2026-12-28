"""Single-image FP4 K64 placement experiment. Host only unless --device is explicit."""
from collections import Counter
from contextlib import ExitStack
from itertools import product
from pathlib import Path
from time import perf_counter_ns as clock
import argparse,ctypes as ct,gzip,json,math,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import chooser as c
from chooser import need,sha,fixed,WORDS,OPS,MASKS
PIN='93c24fc3311ce7b8436c8661f4893dcf4c52a24029d7a6b1d81622aa89d09ec9'
R61='1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542'
BLOCK=4
PAD=16384
SIZE=WORDS*4+2*PAD
S=10**9
P,U,J,F=ct.c_void_p,ct.c_size_t,ct.c_uint,ct.c_float
KEYS=('phase','index','swap','row','position','mask','count')


def schedule():
    for phase,index in (('layout',0),('warm',1)):
        for swap,mask in product((0,1),MASKS):
            yield phase,index,swap,-1,-1,mask,1
    for row in range(6):
        groups=[(1,0),(2,1),(2,0),(1,1)]
        for index,swap in groups[::1 if row%2==0 else -1]:
            seq=(0,1,5,2,4,3)
            for p,x in enumerate(seq[::-1] if (index+swap)%2 else seq):
                mask=MASKS[(x+row)%6]
                if not p:
                    yield 'prime',index,swap,row,-1,mask,BLOCK
                yield 'score',index,swap,row,p,mask,BLOCK


def design():
    seq=list(schedule())
    need(len(seq)==192 and sum(x[-1] for x in seq)==696,'plan volume')
    for index,swap in product((1,2),(0,1)):
        positions=Counter()
        transitions=Counter()
        for r in range(6):
            arms=[x[5] for x in seq if x[0]=='score' and x[1:4]==(index,swap,r)]
            need(len(arms)==len(set(arms))==6,'cycle coverage')
            positions.update(enumerate(arms))
        for i,item in enumerate(seq):
            phase,idx,s,r,p,m,count=item
            if phase!='score' or (idx,s)!=(index,swap):continue
            prev=seq[i-1]
            need(prev[1:5]==(index,swap,r,p-1) and prev[6]==count==BLOCK and
                 prev[0]==('prime' if p==0 else 'score'),'history')
            transitions[prev[5],m]+=1
        need(positions==Counter(product(range(6),MASKS)) and
             transitions==Counter(product(MASKS,MASKS)),'balance')


def setup(root):
    design()
    base=root/'r61'
    for line in fixed(base/'SHA256SUMS',R61).decode('ascii').splitlines():
        h,name=line.split('  ')
        need(Path(name).name==name,'source file')
        fixed(base/name,h)
    sys.path.insert(0,str(base))
    import protocol,observer,review,device
    need(all(Path(m.__file__).resolve().parent==base for m in (protocol,observer,review,device))
         and protocol.release==root,'locked runner')
    rec=json.loads(fixed(HERE/'images.json',PIN))
    header=dict(simulation=False,qualification=None,cubin=rec['selector']['image'],sources={
          f:sha((HERE/f).read_bytes()) for f in ('chooser.py','planes.py','trial.py')},
          runner=R61,reference=c.WAVES,compiler=PIN)
    return rec,header


def host(root,ref,nv,expected):
    import planes
    rows,blob=c.compile_set(root,nv)
    need(rows==expected and sha(blob)==expected['selector']['image'],'compiler replay')
    inputs=planes.prepare(root,ref)
    need([n for _,_,n in inputs]==[1,8192,8192] and
         all(y.size==WORDS and y.nbytes==4*WORDS and len(x)==2 for x,y,n in inputs),'panels')
    print('Host only. Four old images and one selector matched. Three inputs verified.',flush=True)
    return rows['selector'],blob,inputs


def clocks(phase,event,raw,inner,wall):
    need(type(raw) is float and math.isfinite(raw) and raw==F(raw).value and
         0<raw<1200 and 0<event==round(raw*1e6) and 0<inner<=wall<1400000000,'timing')
    if phase!='layout':
        need(min(event,inner)>=1000000 and 2*event>=wall and 2*inner>=wall and
             100*event<=101*wall+100000000,'full launch timing')


class Run:
    def __init__(self,es,w,d,arm,blob,data):
        import numpy as np,device
        self.w=w
        cu,self.stream,self.a,self.b,func,caps,alloc=device.card(
            es,{'selector':arm},{'selector':blob},w.q.SYS)
        self.cu=cu
        self.fn=func['selector']
        d['capacity']=caps['selector']
        need(d['capacity']==2,'capacity')
        self.dst=alloc(BLOCK*SIZE)
        self.read=np.empty(SIZE,'u1')
        self.buffers=[]
        for xs,y,n in data:
            args=[]
            for x in xs:
                buf=alloc(x.nbytes)
                copy=np.empty_like(x)
                cu('cuMemcpyHtoD_v2',buf,P(x.ctypes.data),U(x.nbytes))
                cu('cuMemcpyDtoH_v2',P(copy.ctypes.data),buf,U(x.nbytes))
                need(np.array_equal(copy,x),'upload')
                args.append(buf)
            self.buffers.append((args,y.view('<u4').reshape(-1),n))
        w.guard(True)

    def step(self,item):
        import numpy as np
        phase,index,swap,row,pos,mask,count=item
        t0=self.w.t0
        start=clock()-t0
        self.w.guard()
        need(start<100*S,'trial ceiling')
        xs,gold,n=self.buffers[index]
        args=[xs+[U(self.dst.value+i*SIZE+PAD),J(n),J(mask),J(swap)] for i in range(count)]
        argv=[(P*6)(*(ct.addressof(v) for v in group)) for group in args]
        cu,stream=self.cu,self.stream
        cu('cuMemsetD8Async',self.dst,0x96,U(SIZE*count),stream)
        cu('cuStreamSynchronize',stream)
        begin=clock()-t0
        cu('cuEventRecord',self.a,stream)
        before=clock()-t0
        for vec in argv:
            cu('cuLaunchKernel',self.fn,2040,1,1,256,1,1,0,stream,vec,None)
        cu('cuEventRecord',self.b,stream)
        cu('cuStreamSynchronize',stream)
        end=clock()-t0
        raw=F()
        cu('cuEventElapsedTime',ct.byref(raw),self.a,self.b)
        self.w.guard()
        event=round(raw.value*1e6)
        clocks(phase,event,raw.value,end-before,end-begin)
        h=self.read
        for i in range(count):
            cu('cuMemcpyDtoH_v2',P(h.ctypes.data),U(self.dst.value+i*SIZE),U(SIZE))
            need((h[:PAD]==0x96).all() and (h[-PAD:]==0x96).all(),'boundary')
            need(np.array_equal(h[PAD:-PAD].view('<u4'),gold),'FP32 mismatch')
        checked=clock()-t0
        return dict(zip(KEYS,item),begin_ns=begin,include_start=start,submitted_ns=before,end_ns=end,
                    checked_ns=checked,event_ns=event,wall_ns=end-begin,inner_ns=end-before,
                    ms=raw.value,words=count*WORDS,errors=0,boundaries=True)


def summarize(rows):
    out=[]
    for i,swap,w in product((1,2),(0,1),(4,5)):
        arms=(0,1,1<<w,(1<<w)|1)
        group={m:[r for r in rows if r['phase']=='score' and (r['index'],r['swap'],r['mask'])==(i,swap,m)]
               for m in arms}
        need(all(len(g)==6 for g in group.values()),'complete contrasts')
        times={key:[sum(r[key] for r in group[m]) for m in arms]
               for key in ('wall_ns','event_ns','inner_ns')}
        # Input and mapping held fixed. Each term spans 6 batches x 4 launches.
        effect={key:(ab-a-b+zero)/(6*BLOCK*1e6) for key,(zero,a,b,ab) in times.items()}
        issues=[]
        for j in (1,2,3):
            pairs=[(v[0],v[j]) for v in times.values()]
            if len({(x>y)-(x<y) for x,y in pairs})>1 or any(
                    10*x*b>=11*a*y for (x,y),(a,b) in product(pairs,pairs)):
                issues.append('clock contrast '+str(arms[j]))
        if len({(x>0)-(x<0) for x in effect.values()})>1:
            issues.append('interaction direction')
        out.append(dict(index=i,swap=swap,second_warp=w,second_tile=c.owned(w,swap),
                        mask_order=arms,total_ns=times,launches_each=6*BLOCK,issues=issues,
                        interaction_ms=None if issues else effect))
    return out


def audit(d,header):
    import review
    need(set(d)==set(header)|set('complete capacity rows samples seen final_check after_release checkpoints rechecks end_ns'.split())
         and all(d[k]==v for k,v in header.items()) and d['simulation'] is header['simulation'] and
         d['complete'] is True and type(d['capacity']) is int and d['capacity']==2,'trial identity')
    last=0
    integers=KEYS[1:]+tuple(('begin_ns include_start submitted_ns end_ns checked_ns wall_ns '
                             'event_ns inner_ns words errors').split())
    for r,item in zip(d['rows'],schedule(),strict=True):
        need(set(r)==set(integers)|{'phase','ms','boundaries'} and
             all(type(r[k]) is int for k in integers) and tuple(r[k] for k in KEYS)==item,'trial row')
        need(r['errors']==0 and r['boundaries'] is True and r['words']==item[-1]*WORDS,'results')
        x,a,b,e,y=(r[k] for k in ('include_start','begin_ns','submitted_ns','end_ns','checked_ns'))
        need(last<=x<a<=b<e<y and x<100*S and r['wall_ns']==e-a and r['inner_ns']==e-b,'timeline')
        clocks(item[0],r['event_ns'],r['ms'],r['inner_ns'],r['wall_ns'])
        last=y
    coverage=review.meter(d,d['rows'],first=24,required=('prime','score'))
    need(coverage['bracket_W']>0 and all(z['W']>0 for z in d['samples']),'meter')
    return dict(simulation=d['simulation'],qualification=None,coverage=coverage,
                contrasts=summarize(d['rows']))


def measure(folder,header,inputs):
    import observer
    quiet,eng=observer.dependencies()
    need(not quiet.competing() and ct.sizeof(observer.Client)==24,'busy or ABI')
    d=dict(header,complete=False,rows=[])
    folder.mkdir()
    try:
        with ExitStack() as monitors:
            w=observer.Monitor(monitors,d,quiet,eng)
            try:
                w.ready()
                try:
                    with ExitStack() as es:
                        run=Run(es,w,d,*inputs)
                        try:
                            for item in schedule():
                                d['rows'].append(run.step(item))
                        finally:
                            w.guard(True)
                            d['final_check']=True
                finally:
                    w.guard(True)
                    d['after_release']=True
            finally:
                d['end_ns']=clock()-w.t0
        d['complete']=True
        audit(d,header)
    except BaseException as exc:
        d.update(complete=False,exception_type=type(exc).__name__)
        raise
    finally:
        with (folder/'masks.json.gz').open('xb') as f:
            f.write(gzip.compress(json.dumps(d,allow_nan=False).encode(),mtime=0))
    print('Short comparison saved. No qualification.')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--reference',type=Path)
    ap.add_argument('--compiler',type=Path)
    mode=ap.add_mutually_exclusive_group()
    mode.add_argument('--device',type=Path)
    mode.add_argument('--review',type=Path)
    args=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
    base=args.root.resolve()
    images,meta=setup(base)
    if args.review:
        print(json.dumps(audit(json.loads(gzip.decompress(args.review.read_bytes())),meta)))
    else:
        need(args.reference and args.compiler,'reference and compiler')
        inputs=host(base,args.reference.resolve(),args.compiler.resolve(),images)
        if args.device:
            measure(args.device.resolve(),meta,inputs)
