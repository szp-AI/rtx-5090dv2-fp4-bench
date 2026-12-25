"""R33. Read-only CPU recount, no driver/toolkit required. Python 3.12, NumPy."""
import gzip, json, sys, hashlib, math
from pathlib import Path
import numpy as np
from k780_run33 import schedule,order_b,order_c
from k780_build33 import SEED,SWEEP,SHARES,WAVES,check,host_key,sources,MAN,all_hosts

ROOT=Path(__file__).resolve().parent
def wall(row):return row['end']-row['start']
def count(row):return row['depth']*len(row['events'])
def work(doc,row):return doc['inputs'][row['key']]['ops']*count(row)
def rate(doc,rows,event=False):
    den=sum(sum(r['events']) if event else wall(r) for r in rows)
    return sum(work(doc,r) for r in rows)/den/1000

def stats(d,rows):
    t=rate(d,rows)
    deltaJ=sum(r['after'][1]-r['before'][1] for r in rows)/1000
    secs=sum(wall(r) for r in rows)/1e9
    return dict(n=len(rows),launches=sum(count(r) for r in rows),seconds=secs,wall_TOPS=t,
                event_TOPS=rate(d,rows,True),raw_energy_delta_J=deltaJ,
                energy_bracket_s=sum(r['after'][0]-r['before'][0] for r in rows)/1e9,
                end_snapshot_W=float(np.mean([r['after'][4] for r in rows]))/1000,
                end_SM_MHz=float(np.mean([r['after'][6] for r in rows])))

def strata(d):
    aa=[];ab=[];aborder=[[],[]];first=[[],[]]
    arows=[r for r in d['rows'] if r['kind']=='AA']
    brows=[r for r in d['rows'] if r['kind']=='AB']
    for i in range(64):
        x,y=[r for r in arows if r['j']==i]
        if x['flip']:x,y=y,x
        aa.append(100*(wall(x)/wall(y)-1))
    for i in range(16):
        r=[x for x in brows if x['j']==i]
        a=[x for x in r if x['tag']=='head12']
        b=[x for x in r if x['tag']=='phase3']
        ab.append([sum(map(wall,a)),sum(map(wall,b))])
        first[r[0]['flip']].append(ab[-1])
        for x,y in zip(a,b):aborder[int(y['slot']<x['slot'])].append([wall(x),wall(y)])
    def delta(q):
        x,y=np.sum(q,axis=-2).T
        return 100*(x/y-1)
    a=np.array(ab)
    wins=int(np.sum(a[:,0]>a[:,1]))
    n=int(np.sum(a[:,0]!=a[:,1]))
    p=sum(math.comb(n,i) for i in range(wins,n+1))/2**n
    rng=np.random.default_rng(331010)
    boot=delta(a[rng.integers(0,len(a),(40000,len(a)))])
    byseed=100*(a[:,0]/a[:,1]-1)
    return dict(aa_reference='phase3',aa_pairs=len(aa),aa_signed_pct=aa,
        aa_quantiles_pct=np.percentile(aa,[0,5,50,95,100]).tolist(),
        aa_absolute_p95_pct=float(np.percentile(np.abs(aa),95)),aa_max_abs_pct=max(map(abs,aa)),
        ab={t:stats(d,[r for r in brows if r['tag']==t]) for t in ['head12','phase3']},
        seed_deltas_pct=byseed.tolist(),gain_pct=float(delta(a)),
        seed_wins=wins,nonties=n,sign_p_one_sided=p,sign_p_two_sided=min(1,2*min(p,sum(math.comb(n,i) for i in range(wins+1))/2**n)),
        boot95_pct=np.percentile(boot,[2.5,97.5]).tolist(),
        by_first_arm_head_phase_pct=[float(delta(z)) for z in first],
        by_pair_order_head_phase_pct=[float(delta(z)) for z in aborder],
        wins_of_32_pairs=sum(int(x>y) for q in aborder for x,y in q))

def sweep(d):
    result={}
    for w in WAVES:
        rr=[r for r in d['rows'] if r['kind']=='B' and r['waves']==w]
        cells={}
        for tag in SWEEP:
            rows=[r for r in rr if r['tag']==tag]
            m=stats(d,rows)
            frac=SHARES[tag]/100
            for key,f in [('tensor',1-frac),('dp4a',frac)]:m[key+'_TOPS']=m['wall_TOPS']*f
            m['tensor_instr_ns_SM']=m['tensor_TOPS']*1000/8192/170
            m['dp4a_warp_instr_ns_SM']=m['dp4a_TOPS']*1000/256/170
            m['by_seed']=[rate(d,[x for x in rows if x['j']==j]) for j in range(4)]
            m['delta_vs_0_pct']=100*(m['wall_TOPS']/rate(d,[x for x in rr if x['tag']=='p0'])-1)
            cells[str(SHARES[tag])]=m
        result[str(w)]=cells
    return result

def step(d):
    c=d['step']
    T=np.array(c['raw'],dtype=np.float64)
    t=T[:,0]/1e9;e=T[:,1]/1000;u=T[:,3]/1e9;p=T[:,4]/1000
    idx=np.flatnonzero(np.diff(e)>0)+1
    check(np.all(np.diff(t)>0) and np.all(np.diff(e)>=0),'trace clock')
    def cadence(x):return np.percentile(np.diff(x)*1e3,[5,50,95]).tolist()
    ans=dict(samples=len(t),poll_ms=cadence(t),counter_step_ms=cadence(t[idx]),
        instant_change_ms=cadence(u[1:][np.diff(p)!=0]),cycles=[])
    for row in c['cycles']:
        a,b=row['start']/1e9,row['end']/1e9
        def plateau(l,h):
            q=(t>=l)&(t<h);k=(u>=l)&(u<h)
            slope,intercept=np.polyfit(t[q]-a,e[q],1)
            return dict(energy_slope_W=float(slope),intercept_J=float(intercept),
                        instant_W=float(np.mean(p[k])),n=int(q.sum()))
        lo=plateau(a-2.1,a-.25);hi=plateau(a+1,b-.5);tail=plateau(b+.8,b+2.45)
        def edge(when,low,sign):
            y1=hi['energy_slope_W']-low['energy_slope_W']
            y2=hi['instant_W']-low['instant_W']
            cross=(low['intercept_J']-hi['intercept_J'])/y1+a
            changes=idx[1:]
            slopes=np.diff(e[idx])/np.diff(t[idx])
            c0=(lo if sign==1 else tail)
            def first(x,y,mid):
                keep=np.where((x>when-.05)&(x<when+1.6)&((y-mid)*sign>0))[0]
                return None if not len(keep) else float((x[keep[0]]-when)*1000)
            return dict(incremental_ratio=y1/y2,fit_intersection_ms=(cross-when)*1000,
                energy_first_mid_ms=first(t[changes],slopes,(c0['energy_slope_W']+hi['energy_slope_W'])/2),
                instant_first_mid_ms=first(u,p,(c0['instant_W']+hi['instant_W'])/2))
        ans['cycles'].append(dict(load_s=b-a,pre=lo,high=hi,post=tail,rise=edge(a,lo,1),fall=edge(b,tail,-1)))
    return ans

def shadow_stats(d,r):
    a=np.array(r['last_launch'],dtype='i8')
    elapsed=a[:,3]-a[:,2]
    ok=(a[:,0]==a[:,1])&(elapsed>0)&(a[:,4]>0)
    check(a.shape==(1020,5) and np.all(elapsed>0) and np.any(ok),'stamp')
    z=a[ok]
    mhz=1000*z[:,4].sum()/elapsed[ok].sum()
    nsm=len(np.unique(z[:,0]))
    span=int(a[:,3].max()-a[:,2].min())
    mma=d['inputs'][r['key']]['ops']//32768
    eff=mma/(span*170)
    return dict(same_sm_ctas=int(ok.sum()),distinct_sm=nsm,span_ns=span,mean_MHz=float(mhz),
                last_marked_rate=eff,marked_per_cycle=float(1000*eff/mhz),
                single_launch_wall_per_cycle=(float(1000*rate(d,[r])/(170*32.768*mhz)) if count(r)==1 else None))

def fp_study(d):
    out=[]
    for tag in ('dual','shadow'):
        for n in (1,10,100,10000):
            for st in ('rest','warm'):
                rows=[r for r in d['rows'] if r['kind']=='C' and r['tag']==tag and r['target_ms']==n and r['state']==st]
                if not rows:continue
                q=stats(d,rows)
                def rates(event):return np.array([rate(d,[r],event)/(170*32.768) for r in rows])
                wall_r,ev_r=rates(False),rates(True)
                clocks=[];power=[];sampled=0
                for r in rows:
                    x=d['fp_samples'][r['j']]
                    cl=[z[6] for z in x if r['start']<=z[5]<r['end']]
                    pw=[z[4]/1e3 for z in x if r['start']<=z[3]<r['end']]
                    sampled+=int(bool(cl))
                    clocks.extend(cl);power.extend(pw)
                q.update(tag=tag,target_ms=n,state=st,actual_ms_range=[min(map(wall,rows))/1e6,max(map(wall,rows))/1e6],
                     wall_instr_ns_SM=q['wall_TOPS']/(170*32.768),peak_wall_rate=float(wall_r.max()),
                     peak_event_rate=float(ev_r.max()),windows_above=int(sum(wall_r>.415)),events_above=int(sum(ev_r>.415)),
                     sampled_windows=sampled,sm_samples=len(clocks),in_window_mean_MHz=float(np.mean(clocks)) if clocks else None,
                     in_window_mean_instant_W=float(np.mean(power)) if power else None,
                     min_wall_TOPS=float(wall_r.min()*170*32.768),by_seed=[rate(d,[r for r in rows if r['j']==j]) for j in range(4)])
                if tag=='shadow':
                    details=[shadow_stats(d,r) for r in rows]
                    q['last_launch']={k:float(np.median([v[k] for v in details])) for k in details[0] if details[0][k] is not None}
                    q['last_launch']['ctas_different_sm_or_invalid']=sum(1020-v['same_sm_ctas'] for v in details)
                    q['last_launch']['max_marked_rate']=max(v['last_marked_rate'] for v in details)
                    if n==1:
                        q['last_launch']['median_whole_window_rate']=float(np.median(wall_r))
                        q['last_launch']['wall_above_MHz']=[v['mean_MHz'] for x,v in zip(wall_r,details) if x>.415]
                        q['last_launch']['wall_below_MHz']=[v['mean_MHz'] for x,v in zip(wall_r,details) if x<=.415]
                out.append(q)
    return out

def verify(d,redo=False):
    check(d['schema']==33 and d['sm']==170 and d['limit']==400 and d['driver']=='595.79','device')
    check(not d['full_miner'] and not d['continuous'],'scope')
    hashes=set()
    for t,src in sources():
        m=d['images'][t]
        check(m['unit_sha256']==hashlib.sha256(src.encode()).hexdigest(),'source')
        if t in ('head12','phase3','dual'):check(m['cubin_sha256']==MAN[t]['cubin'],'anchor')
        for k in ('cubin_sha256','text_sha256'):
            h=m[k]
            check(len(bytes.fromhex(h))==32 and h not in hashes,'duplicate')
            hashes.add(h)
        if t in SHARES:
            n=SHARES[t]*40//100
            check(m['dp_pct']==SHARES[t] and m['sites']['IMMA']==2*(40-n) and m['sites']['IDP']==64*n,'split')
    check(len(hashes)==18 and len(d['inputs'])==104,'images and fixtures')
    if redo:check({k:m for k,(_,m) in all_hosts().items()}==d['inputs'],'CPU')
    for k,v in d['inputs'].items():
        kind,j,w,steps=k.split('_')
        check(v['seed']==SEED[kind][int(j)],'seed')
        if kind=='C':
            check(v['rounds']==int(steps) and v['ops']==1020*128*64*128*4*int(steps) and v['ops']==v['omma']*32768,'fp')
        else:
            check(v['grid']==[10,17*int(w)] and v['k']==65536 and v['ops']==170*int(w)*160*256*65536*2,'work')
    targets=[(k,j,tag,slot,flip) for k,j,flip,tags in schedule() for slot,tag in enumerate(tags)]
    targets+=[('B',j,tag,slot,slot//6) for j,w,tags in order_b() for slot,tag in enumerate(tags)]
    r=d['rows']
    check(len(r)==580 and len(targets)==384,'count')
    check([(x['kind'],x['j'],x['tag'],x['slot'],x['flip']) for x in r[:384]]==targets,'sequence')
    check([x['waves'] for x in r[192:384]]==[w for j,w,tags in order_b() for tag in tags],'grid sequence')
    check([(x['j'],x['target_ms'],x['state'],x['rep'],x['tag']) for x in r[384:]]==
          [(j,*q) for j in range(4) for q in order_c(j)],'cold and hot order')
    def want(x):return [h for n,h in d['inputs'][x['key']]['outputs']]
    check(len(d['controls'])==29 and all(x['got']==want(x) for x in d['controls']+[d['step']]),'pilot')
    samples=[d['latest']]+d['step']['safety']
    last=0
    for x in r:
        tag=x['tag'];k=x['kind'];n=x.get('target_ms',0);w=x.get('waves',1)
        check(x['key']==host_key(k,x['j'],w,512 if n==1 else 1024),'case')
        check(d['images'][tag]['cubin_sha256']==x['cubin'] and x['checked']==want(x),'image/result')
        check(last<x['before'][0]<x['start']<x['end']<x['after'][0] and x['before'][1]<=x['after'][1],'time')
        last=x['end']
        check(min(x['events'])>0 and max(x['events'])<770000000,'events')
        if k=='C':
            check(x['depth']=={1:1,10:5,100:49,10000:48}[n] and
                  (len(x['events'])==1 if n<10000 else wall(x)>=10**10),'FP4 depth')
        else:check(w*count(x)==(32 if k=='B' else 128),'work match')
        samples.append(x['safety'])
        samples.extend(x.get('internal_checks',[]))
    check(all(m['limit']==400 and m['C']<70 and not m['reasons']&232 for t,m in samples),'limits')
    return dict(limit_samples=len(samples),peak_sample_C=max(m['C'] for _,m in samples),windows=len(r),
                controls=len(d['controls']),timed_launches=sum(map(count,r)),seconds=sum(map(wall,r))/1e9)

def summarize(d,redo=False):
    p=verify(d,redo)
    primary=[]
    for ms in (1,10,100,10000):
        rows=[r for r in d['rows'] if r['tag']=='dual' and r['target_ms']==ms]
        q=stats(d,rows)
        v=[rate(d,[r]) for r in rows]
        q.update(target_ms=ms,above_reference=sum(x>2311.7824 for x in v),above_goal=sum(x>=3352 for x in v),
                 wall_instr_ns_SM=q['wall_TOPS']/(170*32.768),peak_TOPS=max(v),min_TOPS=min(v),
                 ms=[wall(r)/1e6 for r in rows],by_window=v)
        primary.append(q)
    return dict(validation=p,calibration=step(d),A=strata(d),B=sweep(d),C=fp_study(d),dual=primary,
                images={k:{f:m[f] for f in ('registers','loads','stores','resident_ctas','cubin_sha256','text_sha256')}
                        for k,m in d['images'].items()})

def matched(s,base,redo=False):
    from k780_bridge33 import prepare2,order2,SEEDS,LENGTH
    check(s['limit']==400 and s['sm']==170 and s['gpu']==base['gpu'] and s['driver']==base['driver'],'C2 GPU')
    check(set(s['images'])=={'dual','shadow'} and all(v==base['images'][k] for k,v in s['images'].items()),'C2 bins')
    if redo:check({k:m for k,(_,m) in prepare2().items()}==s['inputs'],'C2 reference')
    R=s['rows']
    check([(x['j'],x['rounds'],x['depth'],x['tag']) for x in R]==
          [(j,n,cnt,tag) for j in range(len(SEEDS)) for n,cnt,tag in order2(j)],'C2 schedule')
    check(len({v['seed'] for v in s['inputs'].values()})==8,'C2 seeds')
    check(not set(SEEDS).intersection(v['seed'] for v in base['inputs'].values()),'overlap')
    for j,seed in enumerate(SEEDS):
        vals=[s['inputs'][f'{j}_{n}'] for n in LENGTH]
        check(all(v['seed']==seed and v['inputs']==vals[0]['inputs'] and v['rounds']==n and
                  v['ops']==1020*128*64*128*4*n and v['omma']*32768==v['ops'] for n,v in zip(LENGTH,vals)),'C2 fixture')
    def want(x):return [h for n,h in s['inputs'][x['key']]['outputs']]
    check(len(s['controls'])==6 and all(x['got']==want(x) for x in s['controls']),'C2 pilot')
    last=0
    for x in R:
        check(x['cubin']==s['images'][x['tag']]['cubin_sha256'] and x['key']==str(x['j'])+'_'+str(x['rounds']),'C2 id')
        check(x['checked']==want(x) and x['safety'][1]['limit']==400 and x['safety'][1]['C']<70,'C2 correctness')
        check(last<x['before'][0]<x['start']<x['end']<x['after'][0] and x['before'][1]<=x['after'][1],'C2 time')
        last=x['end']
        check(len(x['events'])==1 and 0<x['events'][0]<770000000,'C2 event')
    comparison=[]
    for k in ('dual','shadow'):
        for n in LENGTH:
            for depth in (1,6144//n):
                rows=[x for x in R if x['tag']==k and x['rounds']==n and x['depth']==depth]
                check(len(rows)==8,'C2 cell')
                q=stats(s,rows)
                v=[rate(s,[r]) for r in rows]
                q.update(rounds=n,depth=depth,tag=k,by_seed=v,ms=[wall(r)/1e6 for r in rows],
                    peak_TOPS=max(v),above_reference=sum(y>2311.7824 for y in v),above_goal=sum(y>=3352 for y in v))
                if k=='shadow':
                    z=[shadow_stats(s,x) for x in rows]
                    q['last_launch_by_seed']=z
                    q['median_last_launch']={h:float(np.median([t[h] for t in z])) for h in z[0] if z[0][h] is not None}
                comparison.append(q)
    return dict(windows=len(R),controls=len(s['controls']),timed_launches=sum(map(count,R)),
        seconds=sum(map(wall,R))/1e9,peak_sample_C=max(x['safety'][1]['C'] for x in R),cells=comparison)

def read_files(redo=False):
    def read(file,h):
        buf=(ROOT/file).read_bytes()
        check(hashlib.sha256(buf).hexdigest()==h,file)
        return json.loads(gzip.decompress(buf))
    base=read('k780_measure33.json.gz','31183336c47b408c4e7a08ed34455b9d6cba8a7290f18854a2e367b461a48479')
    follow=read('k780_matched33.json.gz','84e8828b4357a9eeff67d46ce1d5ba7c1636496693d534228798ef838cedf604')
    obj=summarize(base,redo)
    obj['C2']=matched(follow,base,redo)
    return obj

if __name__=='__main__':
    import contextlib
    with contextlib.redirect_stdout(sys.stderr):
        result=read_files('--inputs' in sys.argv)
    if '--json' in sys.argv:print(json.dumps(result,indent=2,allow_nan=False))
    else:
        public=json.loads((ROOT/'r33_summary.json').read_bytes())
        check(public==result,'summary difference')
        print('PASS',result['validation'],result['C2']['windows'],'follow-up windows')
