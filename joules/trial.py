"""Supervised fixed-resource FP4 order x scale comparison. Offline unless --device."""
from pathlib import Path
from contextlib import ExitStack
from collections import Counter
from time import perf_counter_ns as clock
from itertools import permutations,product
import sys,json,math,argparse,ctypes as ct,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import factors as f

TAGS=('qr34','qc34','qc32','qr32')
ORDERS=('0132','1203','2310','3021')
BATCHES=48
OPS=70093866270720
WORDS=4177920
PIN='db0e611f94dc025d19ab2271868d73835134bf725fb92dc94c7585c1213c06f6'
S=10**9
CLOCKS=('event_ns','wall_ns','inclusive_ns')


def need(x,msg):
    if not x:
        raise ValueError(msg)


def plan(k):
    need(type(k) is int and 0<=k<4,'session')
    for i,phase in enumerate(('layout','warm')):
        for tag in TAGS:
            yield phase,i,-1,tag,1
    for i in range(2):
        idx=(3,4)[i^(k%2)]
        for t in ORDERS[k][::1 if idx==3 else -1]:
            for _ in range(BATCHES):
                yield 'score',idx,k,TAGS[int(t)],4


def check_order():
    for i in (3,4):
        positions=Counter()
        previous=Counter()
        for k in range(4):
            tags=[row[3] for row in plan(k) if row[1]==i][::BATCHES]
            need(len(tags)==len(set(tags))==4,'session order')
            positions.update(enumerate(tags))
            previous.update(zip(tags,tags[1:]))
        need(positions==Counter(product(range(4),TAGS)) and
             previous==Counter(permutations(TAGS,2)),'balance')


def context(root):
    check_order()
    f.fp.setup(root)
    b=(f.HOME/'factorial.json').read_bytes()
    need(f.sha(b)==PIN,'compiler receipt')
    reg=json.loads(b)
    arms={k:reg[k] for k in TAGS}
    need(all((v['grid'],v['nt'],v['reg'],v['loop_slots'],v['stack'],v['loads'],v['stores'])
             ==(510,128,134,264,0,0,0) for v in arms.values()),'equal resources')
    return arms,dict(images={k:v['image'] for k,v in arms.items()},
        scripts={s:f.sha((f.HOME/s).read_bytes()) for s in ['trial.py','factors.py']},
        reference=f.sha((root/'r61/host.json').read_bytes()),matrix=PIN,qualification=None,
        synthetic=False)


def preflight(root,ref,nv,arms):
    import preflight as p
    _,data=p.replay(ref,root/'r61/host.json')
    import numpy as np
    for (_,desc),answer,_ in data:
        need(np.isin(desc[:,8],[0x7e7e7e7e,0x7f7f7f7f]).all() and answer.size==WORDS,'uniform scale family')
    bins={}
    for k,m,image in f.build(root,nv,TAGS):
        need(m==arms[k],'changed code')
        bins[k]=image
    need(len(bins)==4 and len(data)==9,'inventory')
    print('Host only: matched 4 binaries and',len(data)*WORDS,'control words',flush=True)
    return bins,data


def launch(w,item):
    name,i,side,tag,count=item
    cu=w.cu
    launches=[]
    time=[]
    def track(key,*v):
        if key=='cuLaunchKernel':
            need(len(v)==11 and v[0] is w.fs[tag] and v[1:8]==(510,1,1,128,1,1,0),'dispatch')
            launches.append(clock())
        z=cu(key,*v)
        if key=='cuEventElapsedTime':
            time.append(ct.cast(v[0],ct.POINTER(ct.c_float))[0])
        return z
    w.cu=track
    try:
        r=w.run(*item)
    finally:
        w.cu=cu
    need(len(launches)==count and len(time)==1,'event / shot count')
    return dict(**r,ms=time[0])


def interval(d,group):
    first,last=group[0]['include_start'],group[-1]['checked_ns']
    rows=[v for v in d['samples'] if first+1250000000<=v['start_ns'] and v['sample_ns']<=last-250000000]
    need(len(rows)>=6 and rows[0]['start_ns']<=first+2*S and rows[-1]['sample_ns']>=last-S and
         max(b['sample_ns']-a['start_ns'] for a,b in zip(rows,rows[1:]))<=S and
         all(s['W']>0 for s in rows),'interior samples')
    t=rows[-1]['e0_ns']+rows[-1]['e1_ns']-rows[0]['e0_ns']-rows[0]['e1_ns']
    delta=rows[-1]['delta_mJ']-rows[0]['delta_mJ']
    need(delta>0 and t>2*S,'interior span')
    w=delta*2e6/t
    # Time-integrate the sampled power separately. The two NVML fields are correlated.
    integral=sum((b['sample_ns']-a['sample_ns'])*(a['W']+b['W'])/2 for a,b in zip(rows,rows[1:]))
    watts=integral/(rows[-1]['sample_ns']-rows[0]['sample_ns'])
    need(abs(w/watts-1)<=.10,'inconsistent energy readings')
    return dict(index=group[0]['index'],tag=group[0]['tag'],samples=len(rows),
                wall_ns=sum(r['wall_ns'] for r in group),event_ns=sum(r['event_ns'] for r in group),
                inclusive_ns=last-first,counter_W=w,reading_W=watts,
                mean_clock=sum(s['clock'] for s in rows)/len(rows),
                power_flags=sum(bool(s['flags']&4) for s in rows))


def capacity(caps):
    need(set(caps)==set(TAGS) and all(type(v) is int and v==3 for v in caps.values()),'driver capacity')


def audit(d,header):
    import review
    need(d['complete'] is True and 'exception_type' not in d and d['synthetic'] is header['synthetic'] and
         all(d[k]==v for k,v in header.items()),'incomplete or changed trial')
    k=d['session']
    capacity(d['device_capacity'])
    rows=d['rows']
    last=0
    for r,item in zip(rows,plan(k),strict=True):
        need(tuple(r[v] for v in ('phase','index','side','tag','count'))==item,'order')
        fields='index side count errors words include_start begin_ns end_ns checked_ns wall_ns event_ns'.split()
        need(all(type(r[v]) is int for v in fields) and r['errors']==0 and r['boundaries'] is True and
             r['words']==WORDS*item[-1],'results')
        a,b,c,e=[r[t] for t in ('include_start','begin_ns','end_ns','checked_ns')]
        t=r['ms']
        need(last<=a<=b<c<=e and a<100*S and c-b==r['wall_ns'] and 0<c-b<1400000000 and
             type(t) is float and math.isfinite(t) and t==ct.c_float(t).value and
             0<t<1200 and 0<round(t*1e6)==r['event_ns'] and
             r['event_ns']*100<=101*(c-b)+100000000,'timing')
        if item[0]!='layout':
            need(min(c-b,r['event_ns'])>=1000000 and c-b<=2*r['event_ns'],'full batch clocks')
        last=e
    m=review.meter(d,rows,first=8,required=('score',))
    need(m['bracket_W']>0,'energy')
    out=[interval(d,rows[j:j+BATCHES]) for j in range(8,len(rows),BATCHES)]
    need(len(out)==8,'windows')
    return [dict(w,session=k) for w in out]


def compare(docs,header):
    need(len(docs)==4 and {d['session'] for d in docs}==set(range(4)),'all four sessions')
    windows=sum((audit(d,header) for d in docs),[])
    results=[]
    for i in (3,4):
        groups={tag:[w for w in windows if w['index']==i and w['tag']==tag] for tag in TAGS}
        for key,x,y in [('order4','qr34','qc34'),('order2','qr32','qc32'),
                        ('scaleRow','qr34','qr32'),('scaleColumn','qc34','qc32')]:
            a,b=groups[x],groups[y]
            need(len(a)==len(b)==4,'paired groups')
            speed={t:sum(v[t] for v in a)/sum(v[t] for v in b) for t in CLOCKS}
            x1,y1,x2,y2=(sum(v[t] for v in group) for t in CLOCKS[:2] for group in (a,b))
            diff=abs(x1*y2-x2*y1)
            scale=min(x1*y2,x2*y1)
            need(diff*10<scale and ((x1-y1)*(x2-y2)>=0 or diff*100<scale),'clock disagreement')
            power={t:sum(v[t] for v in b)/sum(v[t] for v in a) for t in ('counter_W','reading_W')}
            results.append(dict(index=i,contrast=key,baseline=x,candidate=y,speed_ratio=speed,
                power_ratio=power,faster_on_all_clocks=min(speed.values())>1,
                lower_on_both_power_fields=max(power.values())<1))
    return dict(status='simulation' if header['synthetic'] else 'short_screen_only',
                qualification=None,comparisons=results,windows=windows)


def measure(k,arms,header,inputs,path):
    import observer,device
    need(device.STRIDE==16744448 and device.PAD==16384 and ct.sizeof(observer.Client)==24,'ABI')
    q,eng=observer.dependencies()
    need(not q.competing(),'busy')
    d=dict(**header,session=k,rows=[],complete=False)
    path.mkdir()
    try:
        with ExitStack() as monitors:
            w=observer.Monitor(monitors,d,q,eng)
            try:
                w.ready()
                try:
                    with ExitStack() as es:
                        runner=device.Work(es,w,d,arms,*inputs)
                        try:
                            capacity(d['device_capacity'])
                            for item in plan(k):
                                d['rows'].append(launch(runner,item))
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
        with (path/'order.json.gz').open('xb') as fh:
            fh.write(gzip.compress(json.dumps(d,allow_nan=False).encode(),mtime=0))
    print('Saved one session, no qualification')


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    cli.add_argument('--validation-dir',type=Path,default=f.DEFAULT)
    cli.add_argument('--reference',type=Path)
    cli.add_argument('--compiler',type=Path)
    cli.add_argument('--session',type=int,choices=range(4))
    mode=cli.add_mutually_exclusive_group()
    mode.add_argument('--device',type=Path)
    mode.add_argument('--review',nargs=4,type=Path)
    a=cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
    f.setup(a.validation_dir.resolve())
    root=a.release.resolve()
    arms,header=context(root)
    if a.review:
        docs=[json.loads(gzip.decompress((p/'order.json.gz').read_bytes())) for p in a.review]
        print(json.dumps(compare(docs,header)))
        return
    need(a.reference and a.compiler,'reference and compiler required')
    inputs=preflight(root,a.reference.resolve(),a.compiler.resolve(),arms)
    if a.device:
        need(a.session is not None,'explicit session required')
        measure(a.session,arms,header,inputs,a.device.resolve())


if __name__=='__main__':
    main()
