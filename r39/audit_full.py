"""Replay anonymous K780 records with Python 3.12 standard library. No CUDA imports."""
from pathlib import Path
import json,gzip,random,hashlib,sys,re
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import intervals
SEEDS=(7157083,8179425,3819463,5697269)
TAGS=['upstream','r26p4','r26v4','r29ahead','r29both','r32packet','r32map']
BASE=TAGS[0]
ALL=set(TAGS+['r32compact','r32spread','u6v'])
SIZE=2720*256
MAC=2720*160*256*65536
def check(x,why):
    if not x:raise ValueError(why)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):
    raw=p.read_bytes()
    return json.loads(gzip.decompress(raw) if p.suffix=='.gz' else raw)
def integrity():
    names=set()
    for row in (ROOT/'SHA256SUMS').read_text('ascii').splitlines():
        value,name=row.split('  ')
        check(re.fullmatch(r'[-A-Za-z0-9_.]+',name) and name not in names,'name')
        check(sha(ROOT/name)==value,'hash '+name)
        names.add(name)
    check({'audit_full.py','test_audit.py','full_trial.py','full.py','reference_full.py',
           'dense_fresh.py','hot02.json.gz','hot01.json.gz','compiled_local.json','verify_cpu.py',
           'intervals.py','aligned_trial.py'}<=names,'manifest')
def checked_images(doc):
    manifest=load(ROOT/'compiled_local.json')
    check(doc['aliases']==manifest['aliases']=={'u6v':'upstream','u6v_check':'upstream_check'},'alias')
    check(set(doc['images'])==ALL|{x+'_check' for x in ALL},'kernels')
    actual={}
    for key,data in doc['images'].items():
        copy=data.copy()
        if key.removesuffix('_check') in TAGS:check(copy.pop('resident_ctas')==1,'CTA')
        if key in TAGS:
            check(copy['sites']['IMMA']==480 and copy['loads']==copy['stores']==copy['stack']==0,'SASS')
            check(copy['nt']==256 and copy['smem'] in [96272,98320],'geometry')
        if key in {'r32compact','r32spread'}:check(copy['loads']>0 and copy['stores']>0,'spills')
        actual[key]=copy
    check(actual==manifest['images'],'compiled images')
    check(len({actual[k]['text_sha256'] for k in TAGS})==len(TAGS),'image uniqueness')
def checked_inputs(doc):
    check([x['seed'] for x in doc['inputs']]==list(SEEDS),'seeds')
    table={}
    for j,item in enumerate(doc['inputs']):
        check(item['lo']==j*2720 and item['hi']==(j+1)*2720 and item['grid']==[170,1],'grid')
        check(item['m']==item['n']==32768 and item['k']==65536,'sizes')
        check(item['ops']==2*MAC and item['imma']*4096==MAC,'MAC')
        check(item['checked']==SIZE and item['selections']==[13,15,7,5][j],'counts')
        check(len(item['inputs'])==6,'plane count')
        for h in item['inputs']+[item[k] for k in ['messages','digests','selected']]:
            check(re.fullmatch('[a-f0-9]{64}',h),'reference')
        table[item['seed']]=item
    for k in ['messages','digests','selected']:check(len({r[k] for r in table.values()})==4,'data reuse')
    return table
def checked_guards(rows):
    w,c,clk,u,flag,limit=rows
    check(0<w<600 and 0<c<63 and 0<clk<4000 and 0<=u<=100 and not flag&232 and limit==400,'telemetry')
def checked_monitor(doc):
    samples=doc['samples']
    check(doc['seen'] and len(samples)>200,'process census')
    prev=0
    for i,(ms,z) in enumerate(samples):
        check(prev<=ms and ms-prev<2000,'sample gap')
        prev=ms
        checked_guards([z[k] for k in ['W','C','clock','util','flags','limit']])
        check(0<=z['other_compute']<.5 and 0<=z['other_engines']<35,'extra work')
        if i<12:check(z['W']<170 and z['C']<60 and z['util']<25,'idle')
    for m in doc['rechecks']:
        check(0<m['sample']<len(samples) and 0<m['wait_ns']<350000000 and m['new_noncompute_rows']>=1,'retry')
        check(0<=m['compute_before']<.5 and 0<=m['compute_after']<.5 and
              0<=m['valid_load_before']<35 and 0<=m['valid_load_after']<35,'retry load')
def window(w,table,t0):
    phase=w['phase']
    seed=w['seed']
    expect=table[seed]['selections']*4
    start,end=w['start_ns'],w['stop_ns']
    check(t0<start<end<160*10**9,'interval ordering')
    rows=w['batches']
    n=w['launches']
    check(n==len(rows)*4 and n>0,'batch count')
    checked_guards(w['post'])
    prev=start
    duration=end-start
    gpu=0
    energy=w['energy_mJ']
    dt={'screen':0,'warm':1500000000,'steady':21000000000}[phase]
    for i,(lo,hi,event,z,k) in enumerate(rows):
        check(prev<=lo<hi<=end and 0<event<=hi-lo<10**9 and k==expect,'batch')
        check((hi-start>=dt)==(i==len(rows)-1),'stop rule')
        checked_guards(z)
        prev=hi
        gpu+=event
    watts=integral=None
    if phase=='steady':
        watts=energy*1e6/duration
        check(200<watts<500,'energy range')
        # Approximate using pre-batch readings. Not an independent power source.
        series=[(start,rows[0][3][0])]+[(b[0],b[3][0]) for b in rows]+[(end,w['post'][0])]
        integral=sum((b[0]-a[0])*(a[1]+b[1])/2 for a,b in zip(series,series[1:]))/duration
        check(abs(integral-watts)<.05*watts,'power consistency')
    else:check(energy is None,'energy phase')
    return dict(tag=w['tag'],side=w['side'],seed=seed,launches=n,selected=n*expect//4,
        wall_ns=duration,event_ns=gpu,wall_TMACs=n*MAC/(1000*duration),event_TMACs=n*MAC/(1000*gpu),
        nvml_W=watts,prebatch_W=integral,peak_C=max(z[3][1] for z in rows),min_clock=min(z[3][2] for z in rows),
        max_clock=max(z[3][2] for z in rows))
def combine(ws):
    n=sum(x['launches'] for x in ws)
    return dict(launches=n,windows=len(ws),wall_s=sum(x['wall_ns'] for x in ws)/1e9,
         wall_TMACs=n*MAC/(1000*sum(x['wall_ns'] for x in ws)),
         event_TMACs=n*MAC/(1000*sum(x['event_ns'] for x in ws)))
def discarded(old,new):
    check(old['complete'] is old['scored'] is False and old['reason']=='digest output r32map'
          and not old['windows'] and len(old['checks'])==6,'first attempt')
    check(old['inputs']==new['inputs'] and old['images']==new['images'] and
          old['aliases']==new['aliases'],'no device change')
    check(old['code']['full_trial.py']=='d6d6fee658dab9b6589c31578a6de5d0c1c5c52e6f775c5b972adefde9a22ae7'
          and all(v==new['code'][k] for k,v in old['code'].items() if k!='full_trial.py'),'first version')
    check(old['checks']==[{k:v for k,v in r.items() if k!='physical'} for r in new['checks'][:6]],'rerun')
def replay(doc):
    check(doc['complete'] is True and doc['scored'] is False and 'reason' not in doc,'status')
    check(doc['group']==4 and doc['macs_per_launch']==MAC,'work')
    check(doc['code']=={k:sha(ROOT/k) for k in
               ['full.py','dense_fresh.py','reference_full.py','full_trial.py']},'scripts')
    checked_images(doc)
    table=checked_inputs(doc)
    checked_monitor(doc)
    runs=doc['windows']
    check(len(runs)==36,'test schedule')
    plan=[]
    diag=[]
    for seed in SEEDS[:2]:
        tags=TAGS[:]
        random.Random(seed).shuffle(tags)
        for side,arm in enumerate([tags,tags[::-1]]):
            plan.extend([('screen',seed,side,k) for k in arm])
        diag.extend([(seed,k) for k in TAGS])
    elapsed={k:sum(w['stop_ns']-w['start_ns'] for w in runs[:28] if w['tag']==k) for k in TAGS}
    winner=min(TAGS[1:],key=elapsed.get)
    check(doc['winner']==winner,'selection')
    for i,arm in enumerate([[BASE,winner],[winner,BASE]]):
        seed=SEEDS[i+2]
        diag.extend([(seed,t) for t in arm])
        for t in arm:plan.extend([(p,seed,i,t) for p in ['warm','steady']])
    check(diag==[(m['seed'],m['tag']) for m in doc['checks']],'digest schedule')
    for m in doc['checks']:
        ref=table[m['seed']]
        check(m['lanes']==SIZE and m['guards'] is True and m['stopped'] is True,'controls')
        check(m['digest']==ref['digests'] and m['count']==ref['selections'] and
              m['selected']==ref['selected'],'result')
        check(re.fullmatch('[a-f0-9]{64}',m['physical']) and
              (m['physical']!=m['digest'])==(m['tag']=='r32map'),'lane order')
    check(plan==[(w['phase'],w['seed'],w['side'],w['tag']) for w in runs],'ABBA')
    t0=0
    stats=[]
    for w in runs:
        stats.append(window(w,table,t0))
        t0=w['stop_ns']
    coverage=intervals.inspect(doc)
    endpoints=intervals.diagnostics(doc,TAGS,MAC)
    discarded(load(ROOT/'hot01.json.gz'),doc)
    screen={k:combine([r for r in stats[:28] if r['tag']==k]) for k in TAGS}
    steady=stats[29::2]
    rates={k:combine([r for r in steady if r['tag']==k]) for k in [BASE,winner]}
    ratio=rates[winner]['wall_TMACs']/rates[BASE]['wall_TMACs']
    return dict(screen=screen,winner=winner,steady=steady,rates=rates,relative_pct=(ratio-1)*100,
        digest_lanes=len(diag)*SIZE,steady_launches=sum(x['launches'] for x in steady),
        steady_selected=sum(x['selected'] for x in steady),all_window_launches=sum(x['launches'] for x in stats),
        all_window_selected=sum(x['selected'] for x in stats),rechecks=len(doc['rechecks']),
        sample_count=len(doc['samples']),observation=coverage,endpoints=endpoints)
if __name__=='__main__':
    if len(sys.argv)==1:integrity()
    path=ROOT/'hot02.json.gz' if len(sys.argv)==1 else Path(sys.argv[1])
    print(json.dumps(replay(load(path)),indent=2,allow_nan=False))
