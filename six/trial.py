"""One bounded, supervised, six-fragment contrast. No GPU unless --device is given."""
from pathlib import Path
from collections import Counter
from contextlib import ExitStack
from itertools import product
from time import perf_counter_ns as clock
import argparse
import ctypes as ct
import gzip
import json
import sys
import math
sys.path.insert(0,str(Path(__file__).resolve().parent))
from six import OPS, WORDS, BASE, attach, build, need, sha, summarize
from oracle import controls

MATRIX='89436b12d612cfb89179c4fa085cbd2ea30ef0d5e3a29ad39d29dfdd5bfbb341'
REF='7686dbb5996877220a7d6049fbd6c199147b9878538da4c0029c204a421ccf91'
FIXED=(8,32,'012345',0)
ORDER=('carry','reread','linear')
TAGS=ORDER+('q0',)
PAIRS=(('linear','carry'),('linear','q0'),('linear','reread'))
CAP=dict(carry=3,reread=4,linear=4,q0=3)
TIMERS=('wall_ns','event_ns')


def locked(name, pin):
    raw=(BASE/name).read_bytes()
    need(sha(raw)==pin, 'unexpected '+name)
    return json.loads(raw)


def pick(root):
    _,_,std=attach(root)
    doc=locked('matrix.json',MATRIX)
    need(summarize(doc)['total']==[216,199,120,110],'compile matrix')
    new={r['spec'][-1]:r for r in doc if tuple(r['spec'][:4])==FIXED}
    need([new[k]['reg'] for k in ORDER]==[66,64,63],'register contrast')
    for r in new.values():
        need(r['stack']==r['stores']==r['loads']==0 and (r['grid'],r['nt'])==(680,256),'geometry')
        need((r['loop']['mma'],r['loop']['count'],len(r['loop']['destinations']))==(192,198,6),'loop')
    return dict(**new,q0=std['q0'])


def plan():
    for name in TAGS:
        yield ('layout',0,-1,-1,-1,-1,name)
    for name in reversed(TAGS):
        yield ('warm',1,-1,-1,-1,-1,name)
    for index in (3,4):
        for turn in range(8):
            rot=(turn*3+index)%8
            for step in (0,1):
                side=step^(index%2)
                s='00010111' if not side else '11101000'
                order=s[rot:]+s[:rot]
                for shift in range(3):
                    pair=(turn+step+index+shift)%3
                    for j in range(-2,8):
                        yield ('prime' if j<0 else 'score',index,side,pair,rot,j,PAIRS[pair][int(order[j])])


def balance(entries):
    counts=Counter()
    for i,row in enumerate(entries):
        phase,index,side,pair,rot,pos,name=row
        if phase!='score':
            continue
        hist=entries[i-2:i+1]
        need(len(hist)==3 and all(r[1:5]==row[1:5] and r[5]==pos+j-2 for j,r in enumerate(hist)),'history')
        counts[index,side,pair,pos,*(PAIRS[pair].index(r[-1]) for r in hist)]+=1
    need(counts==Counter(product((3,4),range(2),range(3),range(8),range(2),range(2),range(2))),'coverage')
    need(len(entries)==968 and entries==list(plan()),'sequence')
    return len(counts)


def header(root, arms):
    return dict(images={k:v['image'] for k,v in arms.items()},
                script={s:sha((BASE/s).read_bytes()) for s in ['six.py','trial.py','oracle.py']},
                inputs=sha((root/'r61/host.json').read_bytes()),matrix=MATRIX,reference=REF,
                sequence=sha(json.dumps(list(plan())).encode('ascii')),qualification=False)


def row(work, entry):
    phase,index,side,pair,rot,pos,tag=entry
    old=work.cu
    raw=[]
    ts=[]
    arm=work.arms[tag]
    def log(k,*arg):
        if k=='cuLaunchKernel':
            need(not ts and len(arg)==11 and arg[0] is work.fs[tag] and
                 arg[1:8]==(arm['grid'],1,1,arm['nt'],1,1,0),'launch')
            ts.append(clock())
        value=old(k,*arg)
        if k=='cuStreamSynchronize' and ts:
            ts.append(clock())
        if k=='cuEventElapsedTime':
            raw.append(ct.cast(arg[0],ct.POINTER(ct.c_float))[0])
        return value
    work.cu=log
    try:
        r=work.run(phase,index,side,tag,1)
    finally:
        work.cu=old
    need(len(ts)==2 and len(raw)==1,'one launch')
    return dict(**r,pair=pair,rotation=rot,position=pos,inner_ns=ts[1]-ts[0],raw_event_ms=raw[0])


def statistics(rows):
    entries=list(plan())
    balance(entries)
    issues=[]
    previous=0
    integers='index side pair rotation position count words errors include_start begin_ns end_ns checked_ns wall_ns event_ns inner_ns'.split()
    for i,(v,e) in enumerate(zip(rows,entries,strict=True)):
        need(set(v)==set(integers+['phase','tag','boundaries','raw_event_ms']),'columns')
        need(all(type(v[k]) is int for k in integers),'integers')
        need((v['phase'],v['index'],v['side'],v['pair'],v['rotation'],v['position'],v['tag'])==e,'row')
        need(v['count']==1 and v['words']==WORDS and v['boundaries'] is True and v['errors']==0,'output check')
        a,b,c,d=[v[x] for x in ('include_start','begin_ns','end_ns','checked_ns')]
        wall,event,raw=v['wall_ns'],v['event_ns'],v['raw_event_ms']
        need(previous<=a<=b<c<=d and c-b==wall and 0<wall<1_400_000_000 and 0<event<1_200_000_000,'time')
        need(type(raw) is float and math.isfinite(raw) and 0<raw<1200 and raw==ct.c_float(raw).value
             and round(raw*1e6)==event and 0<v['inner_ns']<=wall,'clock units')
        if v['phase']!='layout' and (min(wall,event)<10**6 or 100*event>105*wall+10**7 or wall>2*event):
            issues.append('clock envelope '+str(i))
        previous=d
    records=[]
    for index,side,pair in product((3,4),range(2),range(3)):
        group=[r for r in rows if (r['phase'],r['index'],r['side'],r['pair'])==('score',index,side,pair)]
        sums=[]
        for key in TIMERS:
            ns=[sum(r[key] for r in group if r['tag']==tag) for tag in PAIRS[pair]]
            sums.append(ns)
            records.append(dict(index=index,side=side,pair=pair,tags=list(PAIRS[pair]),clock=key,ns=ns,each=32))
        (a,b),(c,d)=sums
        err=abs(a*d-b*c)
        if 10*err>=min(a*d,b*c) or ((a-b)*(c-d)<0 and 100*err>=min(a*d,b*c)):
            issues.append(f'clock ratios {index}/{side}/{pair}')
    return records,issues


def review_doc(root,arms,doc):
    import review
    need(doc['complete'] is True and 'exception_type' not in doc and doc['qualification'] is False,'status')
    need(all(doc[k]==v for k,v in header(root,arms).items()),'contract')
    caps=doc['device_capacity']
    need(set(caps)==set(TAGS) and all(type(caps[k]) is int and 0<caps[k]*arms[k]['nt']<=1536 for k in caps),'capacity')
    rates,issues=statistics(doc['rows'])
    meter=review.meter(doc,doc['rows'],first=8,required=('score',))
    i,j=meter['bracket']
    if caps!=CAP:
        issues.append('driver capacity differs from hypothesis')
    if meter['bracket_W']<=0 or not any(s['W']>0 for s in doc['samples'][i+1:j]):
        issues.append('energy')
    if not issues:
        for r in rates:
            a,b=r['ns']
            r.update(TOPS=[32*OPS/(1000*t) for t in (a,b)],linear_over_control=b/a)
    return dict(status='INCONCLUSIVE' if issues else 'SCREEN_ONLY',issues=issues,records=rates,
                coverage=meter,qualification=False,capacity=caps)


def measure(root,arms,bins,data,target):
    import device,observer
    quiet,eng=observer.dependencies()
    need(not quiet.competing(),'busy')
    doc=dict(**header(root,arms),complete=False,rows=[])
    target.mkdir()
    try:
        with ExitStack() as observers:
            w=observer.Monitor(observers,doc,quiet,eng)
            try:
                w.ready()
                try:
                    with ExitStack() as es:
                        runner=device.Work(es,w,doc,arms,bins,data)
                        try:
                            for e in plan():
                                doc['rows'].append(row(runner,e))
                        finally:
                            w.guard(True)
                            doc['final_check']=True
                finally:
                    w.guard(True)
                    doc['after_release']=True
            finally:
                doc['end_ns']=clock()-w.t0
        doc['complete']=True
        return review_doc(root,arms,doc)
    except BaseException as exc:
        doc.update(complete=False,exception_type=type(exc).__name__)
        raise
    finally:
        with (target/'six.json.gz').open('xb') as f:
            f.write(gzip.compress(json.dumps(doc,allow_nan=False).encode(),mtime=0))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--reference',type=Path)
    p.add_argument('--compiler',type=Path)
    choice=p.add_mutually_exclusive_group()
    choice.add_argument('--device',type=Path)
    choice.add_argument('--review',type=Path)
    a=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    root=a.root.resolve()
    arms=pick(root)
    ref=locked('reference.json',REF)
    print('Protocol:',balance(list(plan())),'scored of',len(list(plan())),'planned launches')
    if a.review:
        d=json.loads(gzip.decompress(a.review.read_bytes()))
        print(json.dumps(review_doc(root,arms,d)))
        return
    if a.reference:
        doc,data=controls(root,a.reference)
        need(doc==ref,'CPU reference')
        print('Checked',doc['words'],'words, plus mixed scales')
    if a.compiler:
        nv=a.compiler.resolve()
        import preflight
        _,_,all_arms=attach(root)
        bins={'q0':preflight.compile_set(nv,all_arms)['q0']}
        for r,cub in build(root,nv,[(*FIXED,k) for k in ORDER]):
            name=r['spec'][-1]
            need(r==arms[name],'compiled bytes')
            bins[name]=cub
        need(set(bins)==set(arms),'missing kernel')
        print('Verified',len(bins),'images, no device used for compilation')
    if a.device:
        need(a.reference and a.compiler,'both reference and compiler required')
        print(json.dumps(measure(root,arms,bins,data,a.device.resolve())))
    elif not a.reference and not a.compiler:
        print('Offline plan only')


if __name__=='__main__':
    main()
