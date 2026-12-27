"""Offline arithmetic and receipt replay. Python 3.12 stdlib, no GPU or network.
The separate lab rebuild additionally regenerates CPU references from the seeds.
"""
from pathlib import Path
import sys,json,gzip,math,hashlib
from fractions import Fraction as F
HERE=Path(__file__).resolve().parent
for lab in ['g1','DV2-P0','DV2-Frontier','prl']:
    sys.path.insert(0,str(HERE/lab))
import wave_audit,replay_pair,partition_audit
from prl_audit import poisson95
G=HERE/'g1'
R=G/'r36'
OPS=70093866270720
WORDS=4177920
def require(t,why):
    if not t:raise ValueError(why)
def read(path):
    b=path.read_bytes()
    return json.loads(gzip.decompress(b) if path.suffix=='.gz' else b)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def signatures():
    p=HERE/'SHA256SUMS'
    entries=p.read_text('utf8').splitlines()
    paths=set()
    for item in entries:
        hashval,name=item.split('  ',1)
        q=(HERE/name).resolve()
        require(HERE in q.parents and name not in paths and sha(q)==hashval,'integrity '+name)
        paths.add(name)
    require(len(paths)>=85,'truncated package')
    return len(paths)
def meter(w):
    s=w['samples'];a,b=w['a'],w['b'];t=[x['at_ns'] for x in s]
    require(w['calls']==2 and w['hz']==1 and len(t)==22 and a<=t[0]<t[-1]<=b and b-a>=20*10**9,'power')
    require(all(i<j for i,j in zip(t,t[1:])) and max([abs(x-a-i*10**9) for i,x in enumerate(t)]
            +[b-t[-1]])<=50000000,'jitter')
    require(all(x['C']<70 and x['limit']==400 and x['k']==j and x['W']>0 and not x['reasons']&232
                for j,x in enumerate(s)),'thermal')
    def integrate(k,right=False):
        vals=[x[k] for x in s]
        z=vals[0]*(t[0]-a)+vals[-1]*(b-t[-1])
        for i,(l,r) in enumerate(zip(t,t[1:])):
            z+=(r-l)*(vals[i+1] if right else (vals[i]+vals[i+1])/2)
        return z/(b-a)
    power=(w['mJ'][1]-w['mJ'][0])*10**6/(b-a)
    require(all(abs(power/integrate('W',x)-1)<=.05 for x in [False,True]),'integral')
    return dict(energy_W=power,trapezoid_W=integrate('W'),right_W=integrate('W',True),
                sm_MHz=integrate('clock'),max_C=max(x['C'] for x in s))
def work(t,n):
    q={'q0':0,'q5':5,'q16':16,'Or4x1s0O1':0}[t]
    return dict(omma=510*4*2*n*(16-q),qmma=510*4*2*n*2*q,ops=OPS*n//32768,words=WORDS)
def evaluate(rows,arms,comparator):
    rec=[]
    for side in (None,0,1):
        for clock in ('wall_ns','event_ns'):
            rate={}
            for arm in arms:
                group=[x for x in rows if x['tag']==arm and (side is None or x['side']==side)]
                require(group,'missing arm')
                rate[arm]=F(OPS*sum(x['launches'] for x in group),1000*sum(x[clock] for x in group))
            ratio=rate[comparator]/rate['q0']
            rec.append(dict(side=side,timer=clock,tops={t:float(x) for t,x in rate.items()},
               change_pct=float((ratio-1)*100),above_relative=ratio>F('1.02244'),
               above_2311_78=[t for t,x in rate.items() if x>F('2311.78')],
               above_2311_7824=[t for t,x in rate.items() if x>F('2311.7824')]))
    return rec
def original(name):
    directory=R/name
    load=lambda f:read(directory/(f+'.json.gz'))
    short=load('q');plan=short['plan'];manifest=load('manifest');end=load('end')
    require(manifest['plan']==plan and short['images']==manifest['images'] and short['completed']
            and end['all_done'] and end['status']=='complete','capture')
    arms=['q0','q5','q16'] if name=='raw' else ['q0','Or4x1s0O1']
    require(set(short['images'])==set(arms) and short['device']['limit']==400 and
            short['device']['sm']==170,'hardware')
    require(len(set(plan['seeds']))==len(plan['bindings'])==14 and len(plan['orders'])==12,'randomization')
    for a,b in plan['orders']+[plan['steady']]:
        require(set(a)==set(arms) and a==b[::-1] and len(a)==len(arms),'reversed order')
    layout=['q16','q0','q5'] if name=='raw' else arms
    seq=[('layout',None,None,t) for t in layout]
    seq+=[('full' if j<12 else 'steady_input',j,None,t) for j in range(14) for t in plan['orders'][j%12][0]]
    seq+=[('joint',j,k,t) for j,p in enumerate(plan['orders']) for k,order in enumerate(p) for t in order]
    require(len(short['checks'])==15*len(arms) and len(short['rows'])==24*len(arms),'coverage')
    total=0;last=0
    def binding(row,j,t):
        v=plan['layout'] if j is None else plan['bindings'][j]
        n=1 if j is None else 32768
        require(row['n']==n and row['work']==work(t,n) and row['cubin']==short['images'][t]['cubin_sha256']
                and row['binding_sha256']==v['binding_sha256'],'work or binding')
        return v
    for spec,r in zip(seq,short['checks']+short['rows'],strict=True):
        require(tuple(r[k] for k in ('phase','j','side','tag'))==spec,'order')
        v=binding(r,spec[1],spec[3])
        require(r['launches']==1 and r['ok'] and not r['errors'] and r['canaries'] and r['words']==WORDS
                and r['expected']==v['output'] and r['got']==[v['output']] and r['inputs']==v['inputs'],'raw check')
        if spec[0]=='joint':
            require(r['begin_ns']>=last and r['end_ns']-r['begin_ns']==r['wall_ns']>0 and r['event_ns']>0,'short clock')
            last=r['end_ns']
        total+=WORDS
    windows=[]
    for i,order in enumerate(plan['steady']):
        for tag in order:
            r=load('long_'+str(i)+'_'+tag)
            v=binding(r,i+12,tag)
            require((r['j'],r['side'],r['tag'])==(i+12,i,tag) and r['status']=='complete','window')
            block=r['blocks'];warm=r['warm_batches'];n=r['launches'];rb=r['readback']
            require(r['slots']==1104 and r['timed_slots']==1024 and r['warm_slots']==80 and r['batch']==4
                and r['remaining_bytes']>=4*2**30 and 0<4*warm<=80 and 0<n==4*(len(block)-warm)<=1024,'capacity')
            for l,h,ev in block:
                require(last<=l<h and ev>0,'block order');last=h
            require(block[warm-1][1]-block[0][0]>=1500000000 and block[warm][0]==r['begin_ns']
               and last==r['end_ns'] and last-r['begin_ns']==r['wall_ns']>=21000000000
               and sum(x[2] for x in block[warm:])==r['event_ns'],'time')
            count=n+4*warm
            require(rb['ok'] and rb['errors']==[0]*count and rb['canary_pairs']==count and
                 rb['words']==WORDS*count and rb['expected']==v['output'],'window comparison')
            total+=count*WORDS
            windows.append(dict(tag=tag,side=i,launches=n,warm=warm*4,wall_ns=r['wall_ns'],event_ns=r['event_ns'],
                 wall_tops=OPS*n/(r['wall_ns']*1000),power=meter(r['meter'])))
    watch=read(R/(name+'.watch.json'))
    require(watch['completed'] and not watch['fault'] and all(x[1]==0 for x in watch['samples'])
            and any(x[-1] for x in watch['samples']),'client census')
    require(total=={'raw':14175682560,'or4':12625674240}[name],'aggregate')
    return dict(checked_words=total,observer_polls=len(watch['samples']),windows=windows,
          short=evaluate(short['rows'],arms,arms[1]),steady=evaluate(windows,arms,arms[1]))
def prl():
    data=read(HERE/'prl/rolling.json')
    old=read(HERE/'prl/previous.json')
    h=2097152*2**32
    require(data['share_hashes']==h and data['window_seconds']==86400 and
            data['windows']==data['seconds']-86400+1 and data['max_report_gap_s']<=70,'PRL interval')
    hr=data['last_hourly']
    require([v['hour'] for v in hr]==list(range(1,25)),'hour sequence')
    last=data['last']
    for row,seconds in [(r,3600) for r in hr]+[(data[k],86400) for k in ('first','last','minima','maxima')]:
        require(abs(row['accepted_THS']-row['accepted']*h/(seconds*10**12))<1e-9,'accepted estimate')
    for key in ['accepted','stale','invalid','error']:
        require(sum(r[key] for r in hr)==last['log_errors' if key=='error' else key],'event counts')
    for key in ['reported_THS','accepted_THS','mean_W']:
        require(abs(sum(r[key] for r in hr)/24-last[key])<1e-8,'weighted mean')
    low,high=[v*h/(86400*10**12) for v in poisson95(last['accepted'])]
    require(max(abs(v-x) for v,x in zip(data['last_conditional_poisson_95'],[low,high]))<1e-8,'share interval')
    require(data['target_accepted_ceiling_count']==math.ceil(F(86400*400*10**12,h)) and
        not any(data['meets'].values()) and max(data['maxima'][k] for k in
        ['accepted_THS','reported_THS','including_stale_THS'])<400,'PRL claims')
    require(old['windows']==old['seconds']-86400+1 and old['rate_missing']==1 and old['device_W_over_440']>0
            and old['accepted']['max_THS']==old['accepted']['most']*h/(86400*10**12),'old run')
    return dict(last=last,maximums=data['maxima'],minimum_shares=data['target_accepted_ceiling_count'],
            windows=data['windows'],older_mixed_power=old['accepted']['max_THS'])
def diagnostic():
    occ=read(R/'occupancy.json')
    d=occ['raw']
    require(not occ['scored'] and d['manual'] and d['passes']==1 and not d['dropped'] and len(d['raw'])==3 and
            len(occ['readbacks'])==5 and len(set(occ['readbacks'][1:]))==1,'occupancy')
    vals=[]
    for name,r in zip(d['planned'],d['raw'],strict=True):
        elapsed,active,warps,tc,issue,eligible=r['counters']
        require(name==r['name'] and 0<active<=elapsed and 0<warps<=48*active,'occupancy sample')
        vals.append(100*warps/(active*48))
    return vals
def replay():
    prev=read(R/'attempt1/end.json.gz')
    require(prev['status']=='capture_incomplete' and prev['performance_pass'] is None and
            prev['free_bytes']<4*2**30 and prev['reason']=='device_headroom','first capture excluded')
    seeds=[set(read(R/path/'q.json.gz')['plan']['seeds']) for path in ['raw','or4','attempt1']]
    require(len(set.union(*seeds))==42,'seed reuse')
    g1=original('raw');alternate=original('or4')
    require(all(not r['above_relative'] and not r['above_2311_78'] and not r['above_2311_7824']
        for d in [g1,alternate] for period in ['short','steady'] for r in d[period]),'screen gate')
    wave=wave_audit.replay(*wave_audit.load(G/'wave01'))
    pair=HERE/'DV2-P0'
    p=replay_pair.replay(pair/'batch01',pair/'batch03')
    require(not p['sparse']['may_qualify'],'alternate confirmation')
    result=dict(g1=g1,or4=alternate,q16_occupancy_percent=diagnostic(),waves=wave,pair=p,
            partition=partition_audit.audit(),prl=prl())
    return result
def summary(z):
    for key in ['g1','or4']:
        d=z[key]
        print(key,d['checked_words'],'words',d['steady'][0]['tops'])
    print('Wave trials',len(z['waves']['arms']),'arms,',z['waves']['counter_match'],'matching instruction counts')
    for kind in ['integer','sparse']:
        p=z['pair'][kind]
        print('Paired',kind,p['steady']['tops'],p['confirm']['tops'])
    for kind,x in z['partition']['heldout']['combined'].items():
        print('Placement',kind,x['windows_aggregated'])
    print('PRL last 24 h',z['prl']['last']['reported_THS'],'reported,',z['prl']['last']['accepted_THS'],'accepted estimate')
    print('Replay passed. Neither sustained target has passed.')
if __name__=='__main__':
    if '--no-manifest' not in sys.argv:
        checked=signatures()
        if '--json' not in sys.argv:print('Files checked',checked)
    result=replay()
    if '--json' in sys.argv:print(json.dumps(result,indent=2,allow_nan=False))
    else:summary(result)
