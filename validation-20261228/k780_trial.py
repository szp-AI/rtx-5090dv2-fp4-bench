"""Finite test of standard K780 arithmetic on published synthetic fixtures.
All pool, account, production work and process-control interfaces are absent.
The primary comparison (fold28 vs old) is fixed before any timing.
"""
from pathlib import Path
from time import perf_counter_ns as clock
from contextlib import ExitStack
from copy import deepcopy
import sys,argparse,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import need,read,save,sha,encode,number,NS
import k780_compile as build,matched,stream_meter
from stream_device import fixed,wait_idle,R61
STATIC=read(root/'k780_build.json')
TAGS=STATIC['eligible']
COUNT=2720*256
MAC=2720*160*256*65536
SCREEN=(TAGS,'old',[0,1],'K780/paired/1')
PRIMARY='fold28'
HOLDOUT=[2,3]*4
REQUIRED={'full_trial.py':'f2ed951f32e5fa449dba7958156a262c1d5715056cd51ce9db46f734c7158b07',
          'reference_full.py':'ff6d58ee56aa0ef68237e900caece2bdd8a47832c62974b275a683cbdbd183f6',
          'full.py':'f24df682b7c2a94f2e610e600197d6818b425d49d5466b48b648a6633f133c34',
          'dense_fresh.py':'9b9e74b2923d1be179362f3cd75776a2f127b261ca9c0efc955fda3c2fd84c9e'}
def load_lab(pw,release):
    base=pw/'r39' if (pw/'r39/full.py').is_file() else pw/'kernel-offline'
    for name,v in REQUIRED.items():fixed(base/name,v)
    fixed(pw/'g1/k780_run32.py','d6c969ba1d5247cd853040edd25cce6053de5350bbe28c7d9fecb66b5ada1c24')
    core=release/'r61'
    for line in fixed(core/'SHA256SUMS',R61).decode('ascii').splitlines():
        h,n=line.split('  ');need(Path(n).name==n,'trial source');fixed(core/n,h)
    sys.path.insert(0,str(core))
    import observer
    q,eng=observer.dependencies()
    full,trial=build.modules(pw)
    need(trial.MACS==MAC and trial.WORDS==COUNT and trial.N==4 and trial.CAP==4096,'geometry')
    need(len(TAGS)==9 and TAGS[0]=='old' and PRIMARY in TAGS,'candidates')
    trial.negative()
    return full,trial,observer,q,eng
def fixture(trial):
    data=trial.build_data()
    records=[x[3] for x in data]
    doc=dict(records=records,aggregate_macs=MAC,groups_per_launch=COUNT,arms=TAGS,
             primary=PRIMARY,second='first in screen rank except old and fold28',
             screen=list(matched.screen(*SCREEN)),rotations=HOLDOUT,order=matched.ORDER,
             code={k:STATIC['arms'][k]['cubin_sha256'] for n in TAGS for k in (n,n+'_check')})
    for x in records:
        need(x['checked']==COUNT and x['ops']==MAC*2 and 0<x['selections']<4096,'reference volume')
    return data,doc
def compile_lab(pw,old,nv):
    bins,k=build.compile_set(pw,old,nv,only=TAGS,verbose=False)
    need(k['eligible']==TAGS and k['source_receipt']==STATIC['source_receipt'],'eligibility')
    for tag,m in k['arms'].items():
        need(all(STATIC['arms'][tag][field]==v for field,v in m.items() if field!='same_code_as'),'compiled binary '+tag)
    return bins
from crossed import inputs as crossover_inputs
def steps(other=None,shift=0):
    ids=crossover_inputs('k780',shift)
    need(crossover_inputs('k780',0)==HOLDOUT,'holdout lock')
    if other is None:return list(matched.screen(*SCREEN))
    return list(matched.schedule('old',other,ids))
def sections(other=None,shift=0):
    group=[]
    for s in steps(other,shift):
        key=s['index'] if other is None else (s['side'],s['block'])
        if group and saved!=key:yield group;group=[]
        group.append(s);saved=key
    if group:yield group
def execute_part(bench,values,records,other=None,shift=0):
    for group in sections(other,shift):
        idx=group[0]['index'];verify=TAGS if other is None else ['old',other]
        with ExitStack() as bound:
            bench.bind(bound,values[idx])
            for key in verify:bench.verify(key)
            for plan in group:
                t0,t1,event,pre,selected=bench.batch(plan['arm'],4)
                records.append(dict(**plan,count=4,begin=t0,end=t1,wall_ns=t1-t0,event_ns=event,pre=pre,selected=selected))
def check_rows(records,metadata,other=None,shift=0):
    plan=steps(other,shift)
    need(len(records)==len(plan),'sweep length')
    pairs=[]
    for rec,s in zip(records,plan):
        need(all(rec[k]==v and type(rec[k]) is type(v) for k,v in s.items()),'sequence')
        need(set(rec)==set(s)|set('count begin end wall_ns event_ns pre selected'.split()),'measurements')
        need(all(number(rec[k]) for k in ('count','begin','end','wall_ns','event_ns','selected')),'timing types')
        need(rec['count']==4 and rec['selected']==metadata[s['index']]['selections']*4,'checked groups')
        need(0<rec['event_ns']<800_000_000 and 0<rec['end']-rec['begin']==rec['wall_ns']<NS,'batch duration')
        w,c,hz,u,flags,limit=rec['pre']
        need(all(type(x) in (int,float) and 0<=x<1e16 for x in rec['pre']) and 0<=w<2000 and c<63 and number(flags)
             and not flags&232 and limit==400 and u<=100,'host health')
        pairs.append((rec['begin'],rec['end']))
    return pairs
def checked(d,plan,shift=0):
    ids=crossover_inputs('k780',shift)
    need(type(d.get('shift',0)) is int and d.get('shift',0)==shift,'rotation')
    need(d['complete'] is True and d['plan']==sha(encode(plan)) and d['capacity']=={k:1 for k in plan['code']},'plan')
    meta=plan['records']
    order,ranking=matched.rank(d['screen'],*SCREEN,MAC)
    second=next(k for k in order if k!=PRIMARY)
    need(d['other']==second and PRIMARY!=second,'screen selection')
    sequence=[];wanted=[];pairs={};cursor=13;start=0
    for key,other in [('screen',None),('primary',PRIMARY),('extra',second)]:
        z=d[key];sequence+=check_rows(z,meta,other,shift)
        for group in sections(other,shift):
            tags=TAGS if other is None else ['old',other]
            wanted.extend((k,meta[group[0]['index']]) for k in tags)
        if other:pairs[other]=matched.contrast(z,'old',other,ids,MAC,False)
    need(len(wanted)==len(d['checks'])==82,'independent comparisons')
    for (key,x),r in zip(wanted,d['checks']):
        need(r['tag']==key and r['seed']==x['seed'] and r['digest']==r['physical']==x['digests'] and
             r['selected']==x['selected'] and r['count']==x['selections'] and r['lanes']==COUNT and
             r['guards'] is r['stopped'] is True,'full lanes, controls, output selection')
    need(all(p[1]<=q[0] for p,q in zip(sequence,sequence[1:])),'nonoverlap')
    time_origin=d['bench_start_ns'];need(number(time_origin),'offset')
    cps=stream_meter.replay(d,set(range(13))|{len(d['checkpoints'])-2,len(d['checkpoints'])-1})
    # A bind calls guard once. verify uses one guard plus two batch guards.
    # Each measured batch has one more. Map every timed batch to a live decision.
    for other in [None,PRIMARY,second]:
        for group in sections(other,shift):
            cursor+=1+3*(len(TAGS) if other is None else 2)
            for _ in group:
                a,b=sequence[start]
                need(cps[cursor][1]<=time_origin+a and time_origin+b<=cps[cursor+1][0],'checkpoint placement')
                start+=1;cursor+=1
    need(cursor+2==len(cps) and d['end_ns']<190*NS,'sampling plan')
    samples=d['samples']
    i=max(k for k,x in enumerate(samples) if x['sample_ns']<=time_origin+sequence[0][0])
    j=min(k for k,x in enumerate(samples) if x['start_ns']>=time_origin+sequence[-1][1])
    return dict(scope='synthetic kernel, TMAC/s',screen=ranking,screen_order=order,primary=PRIMARY,
           secondary=second,comparisons=pairs,telemetry=stream_meter.region(d,i,j),checked_lanes=COUNT*len(wanted),
           timed_launches=len(sequence)*4,distinct_cpu_lanes=4*COUNT,real_mining_rate=None)
def measured(modules,values,manifest,bins,where,seconds,shift=0):
    full,trial,observer,q,eng=modules
    trial.TAGS[:]=TAGS
    d=dict(plan=sha(encode(manifest)),checks=[],screen=[],primary=[],extra=[],complete=False)
    if shift:d['shift']=shift
    where.mkdir()
    try:
        wait_idle(q,seconds)
        with ExitStack() as watch_stack:
            watch=observer.Monitor(watch_stack,d,q,eng)
            watch.ready()
            try:
                with ExitStack() as es:
                    b=trial.Benchmark(es,watch,bins,d)
                    d['bench_start_ns']=b.t0-watch.t0
                    d['capacity']={k:v['resident_ctas'] for k,v in b.meta.items()}
                    watch.guard(True)
                    execute_part(b,values,d['screen'])
                    order,_=matched.rank(d['screen'],*SCREEN,MAC)
                    d['other']=next(k for k in order if k!=PRIMARY)
                    print('K780 contrasts',PRIMARY,d['other'],flush=True)
                    execute_part(b,values,d['primary'],PRIMARY,shift)
                    execute_part(b,values,d['extra'],d['other'],shift)
                    watch.guard(True);d['final_check']=True
            finally:
                watch.guard(True);d['after_release']=True;d['end_ns']=clock()-watch.t0
        d['complete']=True
        results=checked(d,manifest,shift)
    except BaseException as err:
        d['complete']=False;d['exception_type']=type(err).__name__
        raise
    finally:save(where/'k780-record.json.gz',d)
    save(where/'k780-result.json',results,False)
    for tag,q in results['comparisons'].items():print(tag,q['clocks']['wall_ns']['pooled'],flush=True)
def main():
    a=argparse.ArgumentParser(description=__doc__)
    for name in ['lab','release','source','compiler']:a.add_argument(name,type=Path)
    m=a.add_mutually_exclusive_group(required=True)
    m.add_argument('--fixtures',action='store_true');m.add_argument('--host',action='store_true');m.add_argument('--device',type=Path)
    a.add_argument('--wait',type=int,default=120)
    args=a.parse_args();pw=args.lab.resolve();rel=args.release.resolve()
    mods=load_lab(pw,rel)
    data,plan=fixture(mods[1])
    dest=root/'k780_inputs.json'
    if args.fixtures and not dest.exists():save(dest,plan,False)
    need(read(dest)==plan,'locked CPU metadata')
    if args.fixtures:return
    bins=compile_lab(pw,args.source.resolve(),args.compiler.resolve())
    print('K780 host verified',len(bins),'binaries',4*COUNT,'CPU lanes',flush=True)
    if args.device:measured(mods,data,plan,bins,args.device.resolve(),args.wait)
if __name__=='__main__':main()
