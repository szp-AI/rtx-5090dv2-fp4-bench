"""Two-predecessor shape/order comparison. Offline unless --device is specified."""
import argparse
from collections import Counter
from contextlib import ExitStack
import ctypes as ct
import gzip
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
import sys
from time import perf_counter_ns as now

ROOT=Path(__file__).resolve().parent
if sha256((ROOT/'screen.py').read_bytes()).hexdigest()!='d5383ad01078314704ca2119dd9dc1ec9e702a647dc271e5bf2e097d79056492':
    raise ValueError('parent screen changed')
sys.path.insert(0,str(ROOT))
import screen as s
from screen import ALL,TAGS,STRATA,need,digest,WORDS
STRIDE=2*16384+4*WORDS
PROFILE='shape-joint-v1'


def jobs():
    for i,phase in enumerate(('layout','warm')):
        for k in ALL:
            yield phase,i,-1,k,1
    for i,d in STRATA:
        # Preserve the original within-row differences, rotate the first arm
        # across inputs, reverse the entire scored sequence in the second half.
        for row in s.sequences(d):
            yield 'prime',i,d,'q0',1
            prev='q0'
            for letter in row:
                lead=ALL[(ALL.index(prev)+i-2)%7]
                k=TAGS[(TAGS.index(letter)+i-3)%6]
                yield 'lead',i,d,lead,1
                yield 'score',i,d,k,1
                prev=k


def design():
    plan=list(jobs())
    need(len(plan)==1454 and all(n==1 for *_,n in plan),'launch count')
    triples=Counter()
    slots=Counter()
    scored=[]
    for layer,(i,d) in enumerate(STRATA):
        a=14+layer*90
        block=plan[a:a+90]
        need(all(r[1:3]==(i,d) for r in block),'input')
        positions=Counter()
        actual=Counter()
        for j,(phase,_,_,k,_) in enumerate(block):
            if j%15==0:
                need(phase=='prime' and k=='q0','row head')
            elif (j%15)%2:
                need(phase=='lead','intermediate')
            else:
                need(phase=='score' and k in TAGS,'score')
                x,y=block[j-2][3],block[j-1][3]
                positions[j%15//2,k]+=1
                actual[x,y,k]+=1
                scored.append((a+j,i,k))
                if i>=2:
                    triples[d,x,y,k]+=1
                if i>=3:
                    slots[d,j,k]+=1
        need(positions==Counter(product(range(1,8),TAGS)),'within-row position')
        need(actual==Counter((x,ALL[(j+i-2)%7],k) for j,x in enumerate(ALL) for k in TAGS),'joint history')
    need(triples==Counter(product((0,1),ALL,ALL,TAGS)),'all two-launch histories')
    need(slots==Counter(product((0,1),[j for j in range(90) if j%15 in range(2,15,2)],TAGS)),'slot rotation')
    need(len(scored)==672 and all(a+b==1469 and x==y and i==j
         for (a,i,x),(b,j,y) in zip(scored,reversed(scored))),'mirror')
    return plan


def encoded(plan):
    return json.dumps(plan,separators=(',',':')).encode('ascii')


def context(base,release):
    f,helper,arms,header=s.context(base,release)
    header.update(profile=PROFILE,schedule=digest(encoded(design())))
    header['scripts']['joint.py']=digest((ROOT/'joint.py').read_bytes())
    return f,helper,arms,header


def dispatch(helper,runner,item):
    # Outside begin_ns..end_ns. No device pointer is retained in the record.
    original=runner.cu
    copied=[]
    def tap(key,*args):
        if key!='cuMemcpyDtoH_v2':
            return original(key,*args)
        dst,src,size=args
        need(not copied and size.value==STRIDE and src.value==runner.out.value and
             dst.value==runner.host.ctypes.data,'readback target')
        start=now()-runner.watch.t0
        value=original(key,*args)
        copied.append((start,now()-runner.watch.t0,size.value))
        return value
    runner.cu=tap
    try:
        row=helper.launch(runner,item)
    finally:
        runner.cu=original
    need(len(copied)==1,'readback count')
    a,b,n=copied[0]
    need(row['end_ns']<a<b<row['checked_ns'],'copy time')
    return dict(row,copy_start_ns=a,copy_end_ns=b,copy_bytes=n)


def guard_end(d,slot):
    a,k=d['checkpoints'][slot]
    return a if k==-1 else d['samples'][k]['sample_ns']


def legacy(d,header):
    # Keep the historical executable unchanged for byte-for-byte replay.
    result=s.audit(d,header)
    for pos,row in enumerate(d['rows']):
        need(guard_end(d,13+2*pos)<row['begin_ns'] and
             guard_end(d,14+2*pos)<row['checked_ns'],'legacy guard boundary')
    return result


def audit(d,header):
    import review
    need(d['complete'] is True and d['synthetic'] is header['synthetic'] and
         all(d[k]==v for k,v in header.items()),'contract')
    extra='complete rows device_capacity samples checkpoints rechecks seen final_check after_release end_ns'
    need(set(d)==set(header).union(extra.split()),'record fields')
    s.capacity(d['device_capacity'])
    rows=d['rows']
    last=0
    fields=('index side count words errors include_start begin_ns end_ns checked_ns event_ns wall_ns '
            'copy_start_ns copy_end_ns copy_bytes').split()
    for r,target in zip(rows,design(),strict=True):
        need(set(r)==set(fields+['phase','tag','boundaries','ms']),'row fields')
        need(tuple(r[v] for v in ('phase','index','side','tag','count'))==target,'dispatch sequence')
        need(all(type(r[k]) is int for k in fields) and r['errors']==0 and r['boundaries'] is True and
             r['words']==WORDS and r['copy_bytes']==STRIDE,'readback')
        a,b,c,e=[r[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        ms=r['ms']
        need(last<=a<b<c<r['copy_start_ns']<r['copy_end_ns']<e and a<100_000_000_000 and
             c-b==r['wall_ns'] and c-b<1_400_000_000,'host clocks')
        need(type(ms) is float and math.isfinite(ms) and ms==ct.c_float(ms).value and 0<ms<1200
             and 0<round(ms*1e6)==r['event_ns'] and r['event_ns']*100<=101*(c-b)+100_000_000,'event')
        if target[0]!='layout':
            need(min(c-b,r['event_ns'])>=1_000_000 and c-b<=2*r['event_ns'],'clock range')
        last=e
    meter=review.meter(d,rows,first=14,required=('score',))
    need(meter['bracket_W']>0 and len(d['checkpoints'])==2923,'monitor')
    for j,r in enumerate(rows):
        need(guard_end(d,13+2*j)<r['begin_ns'] and guard_end(d,14+2*j)<r['copy_start_ns'],'guard overlap')
    comparisons=s.account(rows)
    # Compare the 42 positions after crossing six inputs. Retain all
    # measurements including monitor costs and separately report the clocks.
    for pair in comparisons:
        x,y=pair['base'],pair['test']
        parts={}
        for k in (x,y):
            group=[r for r in rows if r['phase']=='score' and r['index']>=3 and r['tag']==k]
            need(len(group)==84,'group coverage')
            parts[k]=dict(wall_ns=sum(r['wall_ns'] for r in group),
                copy_ns=sum(r['copy_end_ns']-r['copy_start_ns'] for r in group),
                after_copy_ns=sum(r['checked_ns']-r['copy_end_ns'] for r in group),
                total_ns=sum(r['checked_ns']-r['include_start'] for r in group))
        pair['remaining_spans']=parts
        need(pair['remaining']['wall_ns']==parts[x]['wall_ns']/parts[y]['wall_ns'] and
             pair['remaining']['inclusive_ns']==parts[x]['total_ns']/parts[y]['total_ns'],'aggregate')
    return dict(qualification=None,status='simulation' if header['synthetic'] else 'short_screen_only',
                primary_inputs=list(range(3,9)),comparisons=comparisons)


def measure(helper,arms,header,inputs,folder):
    import observer,device
    need(device.STRIDE==STRIDE and device.PAD==16384 and ct.sizeof(observer.Client)==24,'ABI')
    quiet,eng=observer.dependencies()
    need(not quiet.competing(),'busy')
    plan=design()
    folder.mkdir()
    d=dict(**header,complete=False,rows=[])
    try:
        with ExitStack() as monitors:
            w=observer.Monitor(monitors,d,quiet,eng)
            try:
                w.ready()
                try:
                    with ExitStack() as es:
                        runner=device.Work(es,w,d,arms,*inputs)
                        try:
                            s.capacity(d['device_capacity'])
                            for item in plan:
                                d['rows'].append(dispatch(helper,runner,item))
                        finally:
                            w.guard(True)
                            d['final_check']=True
                finally:
                    w.guard(True)
                    d['after_release']=True
            finally:
                d['end_ns']=now()-w.t0
        d['complete']=True
        report=audit(d,header)
    except BaseException as exc:
        d.update(complete=False,exception_type=type(exc).__name__)
        raise
    finally:
        with (folder/'joint.json.gz').open('xb') as target:
            target.write(gzip.compress(json.dumps(d,allow_nan=False).encode('ascii'),mtime=0))
    print(json.dumps(report))


def main():
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release',type=Path)
    parser.add_argument('--base',type=Path,default=ROOT.parent)
    parser.add_argument('--reference',type=Path)
    parser.add_argument('--compiler',type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--plan',type=Path)
    mode.add_argument('--review',type=Path)
    mode.add_argument('--review-legacy',type=Path,help='strict review of an earlier 878-launch folder')
    mode.add_argument('--device',type=Path,help='supervised trial in a new private directory')
    args=parser.parse_args()
    if args.plan:
        data=encoded(design())
        if not args.plan.exists():
            with args.plan.open('xb') as out:
                out.write(data)
        need(args.plan.read_bytes()==data,'previous plan differs')
        print('Plan only',digest(data))
        return
    release=args.release.resolve()
    if args.review_legacy:
        _,_,_,old=s.context(args.base.resolve(),release)
        doc=json.loads(gzip.decompress((args.review_legacy/'shape.json.gz').read_bytes()))
        print(json.dumps(legacy(doc,old)))
        return
    f,helper,arms,header=context(args.base.resolve(),release)
    if args.review:
        doc=json.loads(gzip.decompress((args.review/'joint.json.gz').read_bytes()))
        print(json.dumps(audit(doc,header)))
        return
    need(args.reference and args.compiler,'compiler and host references required')
    import preflight as host
    doc,data=host.replay(args.reference.resolve(),release/'r61/host.json')
    need(len(data)==9 and sum(x['words'] for x in doc['inputs']['samples'])==9*WORDS,'CPU replay')
    records,bins=s.shape.build(f,release,args.compiler.resolve())
    need(records==arms and set(bins)==set(ALL),'rebuild')
    inputs=bins,data
    print('Host only. Seven images,',9*WORDS,'reference words,',len(design()),'planned launches.',flush=True)
    if args.device:
        measure(helper,arms,header,inputs,args.device.resolve())


if __name__=='__main__':
    main()
