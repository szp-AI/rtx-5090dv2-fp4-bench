"""Full input-position-history crossings for K780 matrix schedules.
No work submission or device configuration. Host-only unless --device is used.
"""
from pathlib import Path
from contextlib import ExitStack
from fractions import Fraction
from collections import defaultdict
import sys,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import sha,read,encode,need,save,NS,number,least_ps
import precheck,client_watch,pdh_spacing,balanced_history as design,section_limits as limits
import k780_trial as k, korder_build as build,matched,stream_meter,stream_device
BUILD=read(root/'korder_build.json')
TAGS=BUILD['kept']
BASE=build.CONTROL
PARAMS=(TAGS,BASE,[0,1],'K780-16-order/1')
RECORDS=read(root/'k780_inputs.json')['records']
PINNED='korder_trial.py section_limits.py pdh_pair.py pdh_spacing.py precheck.py client_watch.py balanced_history.py korder_build.py korder_route.py korder_build.json korder_route.json k780_compile.py k780_inputs.json k780_trial.py k780_build.json matched.py stream_meter.py stream_protocol.py stream_device.py'.split()

def groups(pick):
    if pick is None:
        first=list(matched.screen(*PARAMS))
        for idx in (0,1):yield [x for x in first if x['index']==idx]
        return
    need(pick in TAGS and pick!=BASE,'probe')
    sections=[(2,0),(3,1),(3,0),(2,1)]
    seq=0
    for half in [0,1]:
        for idx,side in (sections[::-1] if half else sections):
            out=[]
            for q in design.section(3,side,half):
                out.append(dict(**q,index=idx,side=side,arm=(BASE,pick)[q['bit']],half=half,ordinal=seq))
                seq+=1
            yield out
def flat(pick):
    return [r for g in groups(pick) for r in g]

def cells(rows):
    step=design.length(3)
    need(len(rows)==step*8,'section count')
    for j in range(4):
        design.require_mirrors(rows[j*step:(j+1)*step],rows[(7-j)*step:(8-j)*step],3)
    pairs=defaultdict(lambda:[[],[]])
    for i,r in enumerate(rows):
        if r['position']<0:continue
        p=rows[i-design.DEPTH:i]
        need(''.join(str(x['bit']) for x in p)==r['history'] and
             all(x['index']==r['index'] and x['block']==r['block'] for x in p),'previous batches')
        key=tuple(r[x] for x in ('index','side','position','history'))
        pairs[key][r['bit']].append(r)
    need(len(pairs)==384 and len(rows)==4816,'full crossing')
    for a,b in pairs.values():
        need([v['half'] for v in a]==[0,1]==[v['half'] for v in b],'mirrors')
        need(sum(x['ordinal'] for x in a)==sum(x['ordinal'] for x in b),'linear trend')
    return pairs

def contract():
    route=read(root/'korder_route.json')
    need(route['assertions']==1120 and route['negative']==2 and route['machine_table']==sha((root/'korder_build.json').read_bytes()),'routes')
    need(TAGS==build.CASES and len(TAGS)==16,'expected binary count')
    for suffix in ('','_check'):
        need(BUILD['variants'][BASE+suffix]['cubin_sha256']==k.STATIC['arms']['fold28'+suffix]['cubin_sha256'],'reference')
    need(all(BUILD['variants'][t]['source_order']==build.checked(build.order(t)) for t in TAGS),'declared order')
    need(all(not any(BUILD['variants'][t][z] for z in ('stack','loads','stores')) for t in TAGS),'spill')
    need(len({BUILD['variants'][t]['text_sha256'] for t in TAGS})==16,'aliases')
    need(len(cells(flat('ii')))==384,'holdout coverage')
    return dict(format='k780-matrix-order-2',sources={p:sha((root/p).read_bytes()) for p in PINNED},
                control=BASE,tags=TAGS,screen=sha(encode(flat(None))),tests={p:sha(encode(flat(p))) for p in TAGS if p!=BASE},
                matrix_macs=k.MAC,scored_launches=6144,all_timed_launches=19584,joint_history=5,marginal_lags=20,device_run=False)
def sealed():
    q=contract()
    need(q==read(root/'korder_plan.json'),'plan changed')
    return sha(encode(q))
def pair(rows,pick):
    table=cells(rows)
    valid=[x for x in rows if x['position']>=0]
    def compare(items,timer):
        count=len(items)//2
        need(count and len(items)==2*count and sum(x['bit'] for x in items)==count,'paired work')
        rate=[Fraction(k.MAC*count*4,sum(x[timer] for x in items if x['bit']==arm)*1000) for arm in [0,1]]
        return dict(control=float(rate[0]),candidate=float(rate[1]),change_pct=float(100*(rate[1]/rate[0]-1)),per_arm=count*4)
    def view(key):
        def slice_by(k,labels,exclude=False):
            return [compare([x for x in valid if (x[k]==q)!=exclude],key) for q in labels]
        result=dict(all=compare(valid,key),sides=slice_by('side',(0,1)),inputs=slice_by('index',(2,3)),
                    halves=slice_by('half',(0,1)),previous=slice_by('history',design.CONTEXTS),
                    min_remove_position=min(z['change_pct'] for z in slice_by('position',range(3),True)),
                    wins=sum(sum(x[key] for x in a)>sum(x[key] for x in b) for a,b in table.values()))
        prior=[q['change_pct'] for q in result['previous']]
        result['nonpositive_histories']=sum(x<=0 for x in prior)
        result['min_history_pct']=min(prior)
        result['consistent']=result['nonpositive_histories']==0 and result['min_remove_position']>0 and all(v['change_pct']>0
                                                for x in ['inputs','sides','halves'] for v in result[x])
        return result
    return dict(pick=pick,control=BASE,cells=len(table),clocks={name:view(name) for name in matched.CLOCKS},
                unit='synthetic TMAC/s',accepted_pool_th=None)

def replay(d):
    need(d['complete'] is True and 'exception_type' not in d and d['contract']==sealed(),'identity')
    need(encode(d['capacity'])==encode({t+s:1 for t in TAGS for s in ('','_check')}),'resident blocks')
    order,rank=matched.rank(d['screen'],*PARAMS,k.MAC)
    other=order[0];need(other==d['pick'],'screen decision')
    shift=d['bench_start_ns'];need(number(shift) and d['end_ns']<900*NS,'duration')
    n=15
    for pick in (None,other):
        for batch in groups(pick):n+=1+3*(2 if pick else len(TAGS))+len(batch)
    need(len(d['checkpoints'])==n,'checkpoint count')
    cp=stream_meter.replay(d,set(range(13))|{n-2,n-1})
    need(cp[11][1]<=shift<=cp[12][0],'bench start')
    extra=set('count begin end wall_ns event_ns pre selected'.split())
    runs=[];cursor=13;checks=0
    for part,pick in [('screen',None),('paired',other)]:
        j=0
        for batch in groups(pick):
            section=cp[cursor][0]
            record=RECORDS[batch[0]['index']]
            cursor+=1
            for name in ([BASE,pick] if pick else TAGS):
                want=dict(tag=name,seed=record['seed'],digest=record['digests'],physical=record['digests'],
                          lanes=k.COUNT,guards=True,stopped=True,selected=record['selected'],count=record['selections'])
                need(checks<len(d['checks']) and encode(want)==encode(d['checks'][checks]),'all lanes')
                checks+=1;cursor+=3
            for plan in batch:
                need(j<len(d[part]),'missing record')
                x=d[part][j];j+=1
                need(set(x)==set(plan)|extra and encode({z:x[z] for z in plan})==encode(plan),'run sequence')
                need(all(number(x[z]) for z in extra-{'pre'}) and x['count']==4 and
                     x['selected']==4*record['selections'],'selected count')
                a,b=shift+x['begin'],shift+x['end']
                need(cp[cursor][1]<=a<b<=cp[cursor+1][0] and 0<x['event_ns']<800_000_000 and
                     (b-a)==x['wall_ns']<NS and least_ps(x['event_ns'])<=1000*(b-a+1_000_000),'batch clock')
                need(x['begin']<870*NS,'finite test')
                watt,temp,hz,u,flags,limit=x['pre']
                need(all(type(v) in (int,float) and 0<=v<1e15 for v in x['pre']) and
                     watt<2000 and temp<63 and u<=100 and number(flags) and not flags&232 and limit==400,'guard')
                limits.check_time(section,b,limits.K_LIMIT)
                runs.append((a,b));cursor+=1
        need(j==len(d[part]),'trailing record')
    need(len(runs)==4896 and cursor==n-2 and checks==len(d['checks'])==48,'trial size')
    samples=d['samples']
    first=max(i for i,q in enumerate(samples) if q['sample_ns']<=runs[0][0])
    last=min(i for i,q in enumerate(samples) if q['start_ns']>=runs[-1][1])
    region=stream_meter.region(d,first,last)
    results=pair(d['paired'],other)
    good=region['max_gap_ns']<=NS
    return dict(artifact=sha(encode(d)),order=order,ranking=rank,trial=results,telemetry=region,
                direction_repeated=all(x['consistent'] for x in results['clocks'].values()) if good else None,
                checked_lanes=checks*k.COUNT,distinct_cpu_lanes=4*k.COUNT,timed_launches=len(runs)*4,
                sustained_mining=None)

def review(dir):
    d=read(dir/'samples.json.gz')
    client_watch.audit(d);pdh_spacing.audit(d)
    val=replay(d)
    need(encode(val)==encode(read(dir/'result.json')),'score')
    return val
def device(mods,values,bins,dir,wait):
    full,trial,observer,q,eng=mods
    for name in TAGS:full.SPECS[name]=(0,0,0,0)
    trial.TAGS[:]=TAGS
    d=dict(complete=False,checks=[],screen=[],paired=[],contract=sealed())
    dir.mkdir()
    try:
        precheck.wait_idle(q,wait)
        with ExitStack() as main:
            watch=pdh_spacing.monitor(observer,main,d,q,eng)
            watch.ready()
            try:
                with ExitStack() as es:
                    b=limits.matrix(trial)(es,watch,bins,d)
                    d['bench_start_ns']=b.t0-watch.t0
                    d['capacity']={name:m['resident_ctas'] for name,m in b.meta.items()}
                    watch.guard(True)
                    for part in ('screen','paired'):
                        if part=='paired':
                            d['pick']=matched.rank(d['screen'],*PARAMS,k.MAC)[0][0]
                            print('Holdout',d['pick'],flush=True)
                        pick=d.get('pick')
                        for g in groups(pick):
                            b.begin_section()
                            with ExitStack() as stage:
                                b.bind(stage,values[g[0]['index']])
                                for name in ([BASE,pick] if pick else TAGS):b.verify(name)
                                for p in g:
                                    a,z,e,pre,hits=b.batch(p['arm'],4)
                                    d[part].append(dict(**p,count=4,begin=a,end=z,wall_ns=z-a,event_ns=e,
                                                        pre=pre,selected=hits))
                            b.check_section()
                            print(part,len(d[part]),'batches',flush=True)
                    watch.guard(True);d['final_check']=True
            finally:
                watch.guard(True);d['after_release']=True;d['end_ns']=k.clock()-watch.t0
        client_watch.audit(d);pdh_spacing.audit(d)
        d['complete']=True
        out=replay(d)
    except BaseException as exc:
        d['complete']=False;d['exception_type']=type(exc).__name__
        raise
    finally:save(dir/'samples.json.gz',d)
    save(dir/'result.json',out,False)
    verified=review(dir)
    print('Synthetic TMAC/s',verified['trial']['clocks']['wall_ns']['all'],flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--device',type=Path);p.add_argument('--review',type=Path)
    p.add_argument('--build',nargs=4,type=Path,metavar=('LAB','RELEASE','OLD','NVRTC'))
    p.add_argument('--wait',type=int,default=35)
    a=p.parse_args()
    print('Order evidence contract',sealed(),flush=True)
    if a.review:
        need(not a.build and not a.device,'replay only')
        print(review(a.review)['trial']['clocks']['wall_ns']['all']);return
    if a.build:
        lab,rel,old,nv=[z.resolve() for z in a.build]
        mods=k.load_lab(lab,rel)
        data,ref=k.fixture(mods[1])
        need(read(root/'k780_inputs.json')==ref,'reference')
        bins,table=build.compile_set(lab,old,nv)
        need(encode(BUILD)==encode(table),'rebuild')
        print('Offline rebuild',len(bins),'images and',k.COUNT*4,'CPU lanes',flush=True)
        if a.device:device(mods,data,bins,a.device,a.wait)
    else:need(a.device is None,'build required')
if __name__=='__main__':main()
