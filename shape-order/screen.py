"""One bounded R61 shape/order comparison. Host only unless explicitly selected."""
from collections import Counter
from contextlib import ExitStack
from itertools import product
from pathlib import Path
from time import perf_counter_ns
from hashlib import sha256
import argparse,ctypes,gzip,json,math,sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
if sha256((ROOT/'shape.py').read_bytes()).hexdigest()!='d974c5e559cc10abe1a772e51333e34fd5340be6afd36ab4b6b1370980ad2859':
    raise ValueError('changed generator')
import shape
from shape import need,digest,TAGS
ALL=('q0',*TAGS)
OPS=70093866270720
WORDS=4177920
CLOCKS=('wall_ns','event_ns','inclusive_ns')
CAPS={'q0':3,'r4':3,'s4':3,'r2':4,'s2':4,'r8':4,'s8':4}
STRATA=tuple((i,side) for side in (0,1) for i in (range(1,9) if not side else range(8,0,-1)))


def sequences(side):
    rows=[[TAGS[(v+j)%6] for v in [0,1,5,5,2,1,3]] for j in range(6)]
    return rows if side==0 else [r[::-1] for r in rows[::-1]]


def plan():
    for i,phase in enumerate(('layout','warm')):
        for tag in ALL:
            yield phase,i,-1,tag,1
    for i,side in STRATA:
        for row in sequences(side):
            yield 'prime',i,side,row[0],1
            yield 'lead',i,side,'q0',1
            for k in row:
                yield 'score',i,side,k,1


def design():
    jobs=list(plan())
    need(len(jobs)==878 and sum(j[4] for j in jobs)==878,'length')
    for i,side in STRATA:
        seq=[k for _,index,d,k,_ in jobs if index==i and side==d]
        need(len(seq)==54 and seq[1::9]==['q0']*6,'leads')
        selected=[(j,k) for j,k in enumerate(seq) if j%9>=2]
        need(Counter((j%9-1,k) for j,k in selected)==Counter(product(range(1,8),TAGS)),'positions')
        expected=Counter(product(ALL,TAGS))
        for lag in (1,2):
            need(Counter((seq[j-lag],k) for j,k in selected)==expected,'lag '+str(lag))
    scored=[(i,k) for phase,i,_,k,_ in jobs if phase=='score']
    need(len(scored)==672 and scored==scored[::-1],'mirror')
    return jobs


def context(base,release):
    f=shape.setup(base)
    f.fp.setup(release)
    import trial
    need((base/'joules/trial.py').resolve()==Path(trial.__file__).resolve(),'dispatch helper')
    arms=shape.receipt()
    header=dict(qualification=None,synthetic=False,contract=shape.PIN,
        scripts={s:digest((ROOT/s).read_bytes()) for s in ('shape.py','screen.py')},
        reference=digest((release/'r61/host.json').read_bytes()),
        schedule=digest(json.dumps(design(),separators=(',',':')).encode('ascii')),
        images={k:arms[k]['image'] for k in ALL})
    need(header['reference']=='acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96','inputs')
    return f,trial,arms,header


def preflight(f,release,nv,ref,arms):
    import preflight as host
    doc,data=host.replay(ref,release/'r61/host.json')
    need(len(data)==9 and sum(x['words'] for x in doc['inputs']['samples'])==9*WORDS,'CPU replay')
    records,bins=shape.build(f,release,nv)
    need(records==arms and set(bins)==set(ALL),'images')
    print('Host only. Seven images,',len(data)*WORDS,'reference words,',len(design()),'planned batches.',flush=True)
    return bins,data


def capacity(v):
    need(v==CAPS and all(type(n) is int for n in v.values()),'unexpected device capacity')


def account(rows):
    groups={}
    for i,side in STRATA:
        arms={}
        for k in TAGS:
            block=[r for r in rows if (r['index'],r['side'],r['tag'],r['phase'])==(i,side,k,'score')]
            need(len(block)==7,'stratum')
            arms[k]=dict(wall_ns=sum(r['wall_ns'] for r in block),
                         event_ns=sum(r['event_ns'] for r in block),
                         inclusive_ns=sum(r['checked_ns']-r['include_start'] for r in block))
        groups[i,side]=arms
    pairs=[('r2','s2'),('r4','s4'),('r8','s8'),('r4','r2'),('s4','s2'),('r8','s2'),('r4','s2')]
    out=[]
    for x,y in pairs:
        by_layer=[]
        for (i,side),g in groups.items():
            layer={k:g[x][k]/g[y][k] for k in CLOCKS}
            by_layer.append(dict(index=i,side=side,ratio=layer))
        def ratio(ids):
            def total(tag,t):
                return sum(g[tag][t] for (i,_),g in groups.items() if i in ids)
            return {k:total(x,k)/total(y,k) for k in CLOCKS}
        out.append(dict(base=x,test=y,layers=by_layer,
            first_two=ratio((1,2)),remaining=ratio(range(3,9)),pooled=ratio(range(1,9)),
            positive_all=all(min(v['ratio'].values())>1 for v in by_layer)))
    return out


def audit(d,header):
    import review
    need(d['complete'] is True and 'exception_type' not in d and d['synthetic'] is header['synthetic']
         and all(d[k]==v for k,v in header.items()),'incomplete or changed record')
    capacity(d['device_capacity'])
    rows=d['rows']
    last=0
    for r,want in zip(rows,design(),strict=True):
        need(tuple(r[k] for k in ('phase','index','side','tag','count'))==want,'order')
        fields='index side count words errors include_start begin_ns end_ns checked_ns event_ns wall_ns'.split()
        need(all(type(r[k]) is int for k in fields) and r['errors']==0 and r['boundaries'] is True and
             r['words']==WORDS*want[-1],'readback')
        a,b,c,e=(r[v] for v in ('include_start','begin_ns','end_ns','checked_ns'))
        ms=r['ms']
        need(last<=a<=b<c<=e and a<100_000_000_000 and c-b==r['wall_ns'] and c-b<1_400_000_000,'time')
        need(type(ms) is float and math.isfinite(ms) and 0<ms<1200 and ms==ctypes.c_float(ms).value
             and 0<round(ms*1e6)==r['event_ns'] and r['event_ns']*100<=101*(c-b)+100_000_000,'event')
        if want[0]!='layout':
            need(min(c-b,r['event_ns'])>=1_000_000 and c-b<=2*r['event_ns'],'clocks')
        last=e
    meter=review.meter(d,rows,first=14,required=('score',))
    need(meter['bracket_W']>0,'power')
    return dict(status='simulation' if header['synthetic'] else 'short_screen_only',
                qualification=None,comparisons=account(rows))


def measure(helper,arms,header,inputs,folder):
    import observer,device
    need(device.STRIDE==16744448 and device.PAD==16384 and ctypes.sizeof(observer.Client)==24,'ABI')
    quiet,eng=observer.dependencies()
    need(not quiet.competing(),'busy')
    d=dict(**header,rows=[],complete=False)
    folder.mkdir()
    try:
        with ExitStack() as monitors:
            w=observer.Monitor(monitors,d,quiet,eng)
            try:
                w.ready()
                try:
                    with ExitStack() as es:
                        runner=device.Work(es,w,d,arms,*inputs)
                        try:
                            capacity(d['device_capacity'])
                            for job in design():
                                d['rows'].append(helper.launch(runner,job))
                        finally:
                            w.guard(True)
                            d['final_check']=True
                finally:
                    w.guard(True)
                    d['after_release']=True
            finally:
                d['end_ns']=perf_counter_ns()-w.t0
        d['complete']=True
        report=audit(d,header)
    except BaseException as exc:
        d.update(complete=False,exception_type=type(exc).__name__)
        raise
    finally:
        with (folder/'shape.json.gz').open('xb') as out:
            out.write(gzip.compress(json.dumps(d,allow_nan=False).encode('ascii'),mtime=0))
    print(json.dumps(report))


def main():
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    cli.add_argument('--base',type=Path,default=ROOT.parent)
    cli.add_argument('--reference',type=Path)
    cli.add_argument('--compiler',type=Path)
    choice=cli.add_mutually_exclusive_group()
    choice.add_argument('--review',type=Path)
    choice.add_argument('--device',type=Path,help='new private directory, supervised use only')
    args=cli.parse_args()
    release=args.release.resolve()
    f,helper,arms,header=context(args.base.resolve(),release)
    if args.review:
        print(json.dumps(audit(json.loads(gzip.decompress((args.review/'shape.json.gz').read_bytes())),header)))
        return
    need(args.compiler and args.reference,'both compiler and host references required')
    inputs=preflight(f,release,args.compiler.resolve(),args.reference.resolve(),arms)
    if args.device:
        measure(helper,arms,header,inputs,args.device.resolve())


if __name__=='__main__':
    main()
