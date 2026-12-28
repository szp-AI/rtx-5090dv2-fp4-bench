"""Synthetic INT8 warp-role trial. The default is a host-only preflight."""
from pathlib import Path
from contextlib import ExitStack
from collections import Counter
from itertools import product,permutations
from time import perf_counter_ns as clock
import argparse,ctypes as ct,json,sys,math,gzip

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import build
from build import need,sha,fixed,WORDS,OPS

IMAGES='6113d9403066fa21ffb169860273150a7b1290b7370e86a0b37227be8188eb1d'
REF='376417f4186fcee8421016ba2a87fb4384e96bbc01a56a07cfd89785ca858ff8'
R61='1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542'
TAGS=('v0','t8','d8','u8','t9','d9','u9','t10','d10','u10')
STEPS=(0,1,9,2,8,3,7,4,6,5)
SHOTS=8
PAD=16384
STRIDE=2*PAD+4*WORDS
P,U,J,F=ct.c_void_p,ct.c_size_t,ct.c_int,ct.c_float
S=10**9


def plan():
    for mode,n in (('layout',1),('warm',8192)):
        for tag in TAGS:
            yield mode,0,-1,-1,tag,n,1
    for row in range(10):
        for index in (row%2,1-row%2):
            order=STEPS if index==0 else STEPS[::-1]
            for pos,j in enumerate(order):
                yield 'score',index,row,pos,TAGS[(row+j)%10],8192,SHOTS


def design():
    schedule=list(plan())
    need(len(schedule)==220 and sum(x[-1] for x in schedule)==1620,'inventory')
    for idx in (0,1):
        sites,edges=Counter(),Counter()
        for row in range(10):
            tags=[a[4] for a in schedule if a[1:3]==(idx,row)]
            need(len(tags)==len(set(tags))==10,'row')
            sites.update(enumerate(tags))
            edges.update(zip(tags,tags[1:]))
        need(sites==Counter(product(range(10),TAGS)) and edges==Counter(permutations(TAGS,2)),'balance')


def setup(root):
    design()
    base=root/'r61'
    for line in fixed(base/'SHA256SUMS',R61).decode('ascii').splitlines():
        digest,name=line.split('  ')
        need(Path(name).name==name,'file name')
        fixed(base/name,digest)
    sys.path.insert(0,str(base))
    import protocol,observer,review,device
    for module in (protocol,observer,review,device):
        need(Path(module.__file__).resolve().parent==base,'runner')
    need(protocol.release==root,'release')
    receipts=json.loads(fixed(HERE/'build.json',IMAGES))
    refs=json.loads(fixed(HERE/'references.json',REF))
    arms={k:dict(receipts[k],nt=512) for k in TAGS}
    for k,m in arms.items():
        need(m['source']==sha(build.source(k).encode()) and 64<m['reg']<=128 and
             m['stack']==m['loads']==m['stores']==0,'preflight')
    return arms,refs,dict(synthetic=False,qualified=None,reference=REF,build=IMAGES,r61=R61,
        images={k:m['image'] for k,m in arms.items()},
        scripts={f:sha((HERE/f).read_bytes()) for f in ('build.py','trial.py')})


def host(root,nv,arms,refs):
    import numpy as np
    front=root/'r38/DV2-Frontier'
    fixed(front/'fixtures.py',build.FIX)
    sys.path.insert(0,str(front))
    import fixtures as f
    need(Path(f.__file__).resolve()==front/'fixtures.py' and len(refs['records'])==2,'fixture')
    data=[]
    for k,rec in zip(f.SETS,refs['records'],strict=True):
        t,z,ref=f.int_data(k)
        f.check_packing('int8',t,z,ref)
        need(k==rec['seed'] and sha(t.tobytes())==rec['t_sha256'] and t.flags.c_contiguous and
             t.dtype==np.dtype('<u4') and t.shape==(340,2,16,32,4),'source')
        gold={}
        for n in (1,8192):
            a=np.ascontiguousarray(ref*n)
            need(a.dtype==np.dtype('<i4') and a.size==WORDS and int(a.max())==64*n*63*63 and
                 sha(a.tobytes())==rec['output_sha256'][str(n)],'reference')
            gold[n]=a.reshape(-1)
        data.append((t,gold))
    images={}
    for k,m,blob in build.compile_set(root,nv,TAGS):
        need(dict(m,nt=512)==arms[k],'executable')
        images[k]=blob
    need(images.keys()==arms.keys(),'inventory')
    print('Host preflight passed. Ten images, two inputs and both lengths.',flush=True)
    return images,data


def capacity(caps):
    need(set(caps)==set(TAGS) and all(type(v) is int and v==1 for v in caps.values()),'one block per SM')


class Work:
    def __init__(self,es,w,d,arms,images,data):
        import device,numpy as np
        self.w=w
        self.cu,self.stream,self.begin,self.stop,self.fs,caps,alloc=device.card(es,arms,images,w.q.SYS)
        d['device_capacity']=caps
        capacity(caps)
        self.out=alloc(STRIDE*SHOTS)
        self.buf=np.empty(STRIDE,dtype='u1')
        self.inputs=[]
        for t,gold in data:
            ptr=alloc(t.nbytes)
            copy=np.empty_like(t)
            self.cu('cuMemcpyHtoD_v2',ptr,P(t.ctypes.data),U(t.nbytes))
            self.cu('cuMemcpyDtoH_v2',P(copy.ctypes.data),ptr,U(t.nbytes))
            need(np.array_equal(copy,t),'input roundtrip')
            self.inputs.append((ptr,gold))
        w.guard(True)

    def run(self,item):
        import numpy as np
        phase,i,row,pos,tag,n,count=item
        i0=clock()-self.w.t0
        self.w.guard()
        need(i0<100*S,'trial ceiling')
        ptr,gold=self.inputs[i]
        repeat=J(n)
        dst=[U(self.out.value+j*STRIDE+PAD) for j in range(count)]
        argv=[(P*3)(ct.addressof(ptr),ct.addressof(p),ct.addressof(repeat)) for p in dst]
        cu,stream=self.cu,self.stream
        cu('cuMemsetD8Async',self.out,0x96,U(count*STRIDE),stream)
        cu('cuStreamSynchronize',stream)
        a=clock()-self.w.t0
        cu('cuEventRecord',self.begin,stream)
        for args in argv:
            cu('cuLaunchKernel',self.fs[tag],170,1,1,512,1,1,0,stream,args,None)
        cu('cuEventRecord',self.stop,stream)
        cu('cuStreamSynchronize',stream)
        b=clock()-self.w.t0
        raw=F()
        cu('cuEventElapsedTime',ct.byref(raw),self.begin,self.stop)
        self.w.guard()
        event=round(raw.value*1000000)
        clocks(phase,a,b,raw.value,event)
        h=self.buf
        for j in range(count):
            cu('cuMemcpyDtoH_v2',P(h.ctypes.data),U(self.out.value+j*STRIDE),U(STRIDE))
            need((h[:PAD]==0x96).all() and (h[-PAD:]==0x96).all(),'boundary')
            need(np.array_equal(h[PAD:-PAD].view('<i4'),gold[n]),'INT32 result')
        checked=clock()-self.w.t0
        return dict(phase=phase,index=i,row=row,position=pos,tag=tag,repeat=n,count=count,
                    include_start=i0,begin_ns=a,end_ns=b,checked_ns=checked,event_ns=event,
                    wall_ns=b-a,ms=raw.value,words=WORDS*count,errors=0,boundaries=True)


def clocks(phase,a,b,ms,event):
    need(0<b-a<1400000000 and type(ms) is float and math.isfinite(ms) and
         0<ms<1200 and ms==F(ms).value and 0<event==round(ms*1000000) and
         100*event<=101*(b-a)+100000000,'clock')
    if phase!='layout':
        need(min(b-a,event)>=1000000 and b-a<=2*event,'clock envelope')


def totals(rows):
    return (sum(r['event_ns'] for r in rows),sum(r['wall_ns'] for r in rows),
            sum(r['checked_ns']-r['include_start'] for r in rows))


def audit(d,header):
    import review
    need(set(d)==set(header)|set(('complete device_capacity rows seen final_check after_release '
                                  'samples checkpoints rechecks end_ns').split()),'receipt fields')
    need(d['complete'] is True and d['synthetic'] is header['synthetic'] and 'exception_type' not in d
         and all(d[k]==v for k,v in header.items()),'identity')
    capacity(d['device_capacity'])
    last=0
    integers='index row position repeat count include_start begin_ns end_ns checked_ns event_ns wall_ns words errors'.split()
    for r,item in zip(d['rows'],plan(),strict=True):
        need(set(r)==set(integers+['phase','tag','ms','boundaries']) and all(type(r[s]) is int for s in integers),
             'row fields')
        need(tuple(r[s] for s in ('phase','index','row','position','tag','repeat','count'))==item,'plan')
        x,a,b,y=[r[s] for s in ('include_start','begin_ns','end_ns','checked_ns')]
        need(last<=x<a<b<y and x<100*S and b-a==r['wall_ns'],'timeline')
        clocks(r['phase'],a,b,r['ms'],r['event_ns'])
        need(r['words']==WORDS*item[-1] and r['errors']==0 and r['boundaries'] is True,'results')
        last=y
    meter=review.meter(d,d['rows'],first=20,required=('score',))
    need(meter['bracket_W']>0 and all(s['W']>0 for s in d['samples']),'counter')
    comparisons=[]
    for i in (0,1):
        groups={k:[r for r in d['rows'][20:] if r['index']==i and r['tag']==k] for k in TAGS}
        for m in ('8','9','10'):
            for base in ('v0','t'+m,'u'+m):
                target='d'+m
                control,other=groups[base],groups[target]
                x,y=totals(control),totals(other)
                delta=abs(x[0]*y[1]-x[1]*y[0])
                small=min(x[0]*y[1],x[1]*y[0])
                need(10*delta<small and (100*delta<small or
                     (x[0]-y[0])*(x[1]-y[1])>=0),'clock disagreement')
                names=('event','wall','with_checks')
                conflict=min(a-b for a,b in zip(x,y))<0<max(a-b for a,b in zip(x,y))
                if conflict:
                    comparisons.append(dict(index=i,baseline=base,target=target,
                                         status='inconclusive',speed_ratio=None,wall_wins_of_10=None,
                                         baseline_ns=dict(zip(names,x)),target_ns=dict(zip(names,y))))
                    continue
                ratios={k:a/b for k,a,b in zip(names,x,y)}
                wins=sum(a['wall_ns']>b['wall_ns'] for a,b in zip(control,other,strict=True))
                comparisons.append(dict(index=i,baseline=base,target=target,
                                        status='descriptive',speed_ratio=ratios,wall_wins_of_10=wins))
    return dict(kind='simulation' if header['synthetic'] else 'synthetic_matrix_short_screen',
                qualified=None,comparisons=comparisons,meter=meter)


def measure(arms,header,inputs,path):
    import observer
    quiet,eng=observer.dependencies()
    need(not quiet.competing() and ct.sizeof(observer.Client)==24,'busy or ABI')
    d=dict(**header,complete=False,rows=[])
    path.mkdir()
    try:
        with ExitStack() as monitors:
            w=observer.Monitor(monitors,d,quiet,eng)
            try:
                w.ready()
                try:
                    with ExitStack() as es:
                        work=Work(es,w,d,arms,*inputs)
                        try:
                            for item in plan():
                                d['rows'].append(work.run(item))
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
        with (path/'roles.json.gz').open('xb') as fh:
            fh.write(gzip.compress(json.dumps(d,allow_nan=False).encode(),mtime=0))
    print('Short matrix trial recorded. No qualification.')


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    mode=cli.add_mutually_exclusive_group()
    mode.add_argument('--device',type=Path)
    mode.add_argument('--review',type=Path)
    cli.add_argument('--compiler',type=Path)
    a=cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    root=a.release.resolve()
    arms,refs,header=setup(root)
    if a.review:
        doc=json.loads(gzip.decompress(a.review.read_bytes()))
        print(json.dumps(audit(doc,header)))
    else:
        need(a.compiler,'compiler')
        inputs=host(root,a.compiler.resolve(),arms,refs)
        if a.device:
            measure(arms,header,inputs,a.device.resolve())


if __name__=='__main__':
    main()
