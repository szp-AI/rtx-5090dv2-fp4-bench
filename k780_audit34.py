"""R34 CPU validation and aggregate estimates. Run from the repository root."""
from k780_run34 import ARMS, MODES, palindrome
from k780_build34 import FP,MM,SCAN,GAPS,REF,SEEDS,hosts,check,Path,D,json,np,random,sources,digest
import gzip,base64,math,sys,itertools
import lzma
from k780_build34 import path_cases
from k780_follow34 import full_code
def extra(k):return json.loads(gzip.decompress((D/'extra'/(k+'.json.gz')).read_bytes()))
def read(k):return json.loads(gzip.decompress((D/'raw'/(k+'.json.gz')).read_bytes()))
def duration(x):return x['end']-x['start']
def ops(x):return M['inputs'][x['key']]['ops']*x['depth']*len(x['events'])
def tops(rows,key=duration):return sum(ops(x) for x in rows)/sum(key(x) for x in rows)/1000
def event(x):return sum(x['events'])
def fmt(rows):
    a=[tops([x]) for x in rows]
    return dict(windows=len(rows),timed=sum(x['depth']*len(x['events']) for x in rows),
        seconds=sum(map(duration,rows))/1e9,wall=tops(rows),cuda=tops(rows,event),peak=max(a),
        hits=sum(v>=3352 for v in a),above=sum(v>2311.7824 for v in a),
        median_us=float(np.median(list(map(duration,rows)))/1000),
        median_post_MHz=float(np.median([x['post'][6] for x in rows])))
def stamps(x):
    a=np.frombuffer(base64.b64decode(x['marks'],validate=True),'<u4').reshape(3,-1,1020).astype('i8')
    return a[0],a[1],a[2]

M=read('manifest')
X=extra('manifest')
def trajectory():
    return [r for i in range(3) for r in read('trajectory'+str(i))['rows']]
def additional():
    return [r for i in range(4) for r in extra('extra'+str(i))['rows']]
def maps(r):
    if 'marks_xz' in r:
        raw=lzma.decompress(base64.b64decode(r['marks_xz'],validate=True))
        return np.frombuffer(raw,'<u4').reshape(3,33,1020,4).astype('i8')
    return [v[:,:,None] for v in stamps(r)]
def key(x):return int(x['key'].split('_')[0][1:])
def ns(x):return int(x['key'].split('_')[1])
def select(rows,t):return [r for r in rows if r['tag']==t]


def verify_sources(full):
    for t,s in [*sources(),('allwarp',full_code())]:
        m=(X if t=='allwarp' else M)['images'][t]
        assert m['unit_sha256']==digest(s.encode()),t
        if t in REF: assert all(m[k]==v for k,v in REF[t].items())
    imgs=dict(M['images'],allwarp=X['images']['allwarp'])
    for h in ('cubin_sha256','text_sha256'):
        assert len(set(x[h] for x in imgs.values()))==len(imgs)==19
        assert M['images']['dual'][h]==X['images']['dual'][h]
    for im in imgs.values():
        assert im['stores']==im['loads']==0
    assert imgs['strips']['wide_ctas']==2 and imgs['strips']['resident_ctas']==1
    assert not imgs['interval']['sites']['OMMA'] and not imgs['interval']['sites']['IMMA']
    for m in (M,X):
        assert m['sm']==170 and m['limit']==m['idle']['limit']==400 and not m['full_miner']
    if full:
        assert json.loads(json.dumps({k:v[1] for k,v in hosts().items()}))==M['inputs']
        for j,seed in enumerate([34609781,34638549,34666421,34680133]):
            assert json.loads(json.dumps(dict(path_cases(seed))[1024][1]))==X['inputs'][f'p{j}_1024']
        print('Verified 267 + 4 host references.',flush=True)
def validate(groups):
    assert {k:len(v) for k,v in groups.items()}==dict(trajectory=72,extra=16,scan=216,gaps=384,
        formats=240,steady=10,integer=128,pilot=120)
    for g,R in groups.items():
        meta=X if g=='extra' else M
        for x in R:
            tag=x['tag']
            m=meta['images']['strips' if tag in ('wide','narrow') else tag]
            inp=meta['inputs'][x['key']]
            assert x['cubin']==m['cubin_sha256']
            assert x['got']==[a[1] for a in inp['outputs']]
            assert x['safe'][1]['limit']==400 and x['end']>x['start']
            assert x['depth']>0 and min(x['events'])>0
            if 'smem' in x:assert x['smem']==(0 if tag=='wide' else m['smem'])
            if g=='extra':assert X['inputs'][x['key']]['ops']==M['inputs'][x['key']]['ops']
            if g=='steady':
                assert duration(x)>=10**10 and key(x)==12 and x['depth']==12 and x['samples']
                assert all(y[1]['limit']==400 for y in x['samples'])
            if g=='gaps':
                assert len(x['delays'])==len(x['events'])==8 and ns(x)==512
                assert abs(sum(x['delays'])+event(x)-x['event_total'])<=1000
            if g=='integer':
                assert (tag in MM and ns(x)==1 and x['depth']==16) or (tag not in MM and ns(x)==16 and x['depth']==1)
            if g in ('formats','steady','pilot'):
                assert x['key'].endswith('_'+tag) and tag in FP
                assert inp['outputs']==meta['inputs'][x['key'].rsplit('_',1)[0]+'_f4']['outputs']
            if g=='formats':assert ns(x)*x['depth']==131072
    for name,num,order,seed in (('scan',12,SCAN,340519),('integer',8,ARMS,341433),
            ('gaps',8,[(x,g) for x in MODES for g in GAPS],345844)):
        rng=random.Random(seed)
        actual=[(key(x),ns(x) if name=='scan' else (x['mode'],x['gap_us']) if name=='gaps' else x['tag']) for x in groups[name]]
        assert actual==[(j,t) for j in range(num) for t in palindrome(order,rng)]
    rng=random.Random(349941)
    assert [(key(x),ns(x),x['tag']) for x in groups['formats']]==[
        (j,n,t) for j in range(12) for n in rng.sample([16384,32768],2) for t in palindrome(FP,rng)]
    assert [x['tag'] for x in groups['steady']]==palindrome(FP,rng)
    for name,num,tags in [('trajectory',12,['dual','trace32','trace128']),('extra',4,['dual','allwarp'])]:
        assert sorted((key(x),x['tag'],x['state']) for x in groups[name])==sorted(
            itertools.product(range(num),tags,['rest','train']))
def groups():
    a={g:read(g)['rows'] for g in ('scan','gaps','integer','formats','steady')}
    a.update(trajectory=trajectory(),extra=additional(),pilot=read('formats')['pilot'])
    return a

def power(v):
    y=np.array(v['raw'],dtype='f8')
    t=y[:,0]/1e9;e=y[:,1]/1e3
    z=np.where(np.diff(e)>0)[0]+1
    dmon=[s.split() for s in v['dmon'] if s.strip() and not s.startswith('#')]
    assert len(dmon)==32 and len(z)>200 and t[-1]-t[0]>30 and np.all(np.diff(e)>=0)
    return dict(span_s=t[-1]-t[0],n=len(t),updates=len(z),change_ms=float(np.median(np.diff(t[z]))*1000),
        counter_slope_W=float(np.polyfit(t,e,1)[0]),aligned_W=(e[z[-1]]-e[z[0]])/(t[z[-1]]-t[z[0]]),
        power_usage_W=float(y[:,9].mean())/1000,instant_W=float(y[:,4].mean())/1000,
        dmon_W=float(np.mean([float(x[1]) for x in dmon])),dmon_SM=float(np.mean([float(x[4]) for x in dmon])),
        usage_range=[float(y[:,9].min()/1000),float(y[:,9].max()/1000)])


def signed_pairs(d):
    pos=sum(x>0 for x in d);neg=sum(x<0 for x in d)
    n=pos+neg
    p=min(1.,2*sum(math.comb(n,i) for i in range(min(pos,neg)+1))/2**n)
    return dict(wins=pos,losses=neg,ties=len(d)-n,p=p,median_pct=float(np.median(d)))
def holm(R):
    out=[]
    for a,b in itertools.combinations(FP,2):
        d=[]
        for j in range(12):
            z=[x for x in R if key(x)==j]
            d.append(100*(tops(select(z,a))/tops(select(z,b))-1))
        out.append(dict(a=a,b=b,**signed_pairs(d)))
    ph=0
    for i,x in enumerate(sorted(out,key=lambda x:x['p'])):
        ph=min(1.,max(ph,(len(out)-i)*x['p']))
        x['p_adjusted']=ph
    return out

def int_summary(rows):
    rates={k:fmt(select(rows,k)) for k in ARMS}
    pairs=[]
    for a,b in [('m3','m0'),('m3x','m0x'),('wide','narrow'),('wide','m10x')]:
        d=[]
        for j in range(8):
            z=[x for x in rows if key(x)==j]
            d.append(100*(tops(select(z,a))/tops(select(z,b))-1))
        pairs.append(dict(a=a,b=b,pct=100*(rates[a]['wall']/rates[b]['wall']-1),**signed_pairs(d)))
    overlap=[]
    for t in ('','x'):
        a=.7/rates['m0'+t]['wall'];b=.3/rates['m10'+t]['wall']
        c=1/rates['m3'+t]['wall']
        overlap.append(dict(mix='m3'+t,serial_TOPS=1/(a+b),relative_to_serial_pct=100*((a+b)/c-1),
            equivalent_overlap_pct=100*(a+b-c)/min(a,b),tensor_TOPS=.7/c,dp_TOPS=.3/c))
    return dict(rates=rates,pairs=pairs,overlap=overlap)
def recovery(rows):
    out={}
    for mode in MODES:
        out[mode]=[]
        for g in GAPS:
            z=[x for x in rows if x['gap_us']==g and x['mode']==mode]
            d=np.array([x['delays'] for x in z])/1000
            u=np.array([x['events'] for x in z])
            v=M['inputs'][z[0]['key']]['ops']/u/1000
            out[mode].append(dict(**fmt(z),gap_us=g,actual_gap_us=np.percentile(d,[10,50,90]).tolist(),
                active_hits=int((v>=3352).sum()),first_active=float(1/np.mean(1/v[:,0])),
                rest_active=float(1/np.mean(1/v[:,1:]))))
    return out
def meter():
    idle,loaded=read('idle'),read('loaded')
    assert not idle['benchmark_context'] and loaded['benchmark_context']
    assert loaded['got']==[h for _,h in M['inputs']['load']['outputs']]
    assert all(v[1]['limit']==400 for r in (idle,loaded) for v in r['safe'])
    v=extra('cadence')
    dm=np.array([line.split() for line in v['dmon'] if line.strip() and not line.startswith('#')])
    assert len(dm)==45 and not v['benchmark_context']
    assert [r['ms'] for r in v['rows']]==[0,5,100,20,20,100,5,0]
    out=[]
    for r in v['rows']:
        a=np.array(r['values'])
        assert r['pre'][1]['limit']==r['post'][1]['limit']==400 and np.all(np.diff(a[:,1])>=0)
        dt,de,_=a[-1]-a[0]
        out.append(dict(ms=r['ms'],n=len(a),start=(a[0,0]-v['start'])/1e9,s=dt/1e9,slope_W=de*1e6/dt))
    return dict(idle=power(idle),loaded=power(loaded),loaded_launches=len(loaded['events'])*loaded['depth'],
        cadence=out,dmon_W=float(dm[:,1].astype(float).mean()),dmon_range=[min(map(int,dm[:,1])),max(map(int,dm[:,1]))],
        dmon_SM=float(dm[:,4].astype(float).mean()))

def probe(r):
    ids,t,c=maps(r)
    assert (ids==ids[0:1]).all() and (ids==ids[:,:,0:1]).all()
    assert np.all(t[0]>=0) and np.min(t[0])==0 and np.all(np.diff(t,axis=0)>0) and np.all(np.diff(c,axis=0)>0)
    idx=ids[0,:,0]
    sms=np.unique(idx)
    assert len(sms)==170
    z=t[0].min(axis=1)
    rank=np.stack([np.where(idx==s)[0][np.argsort(z[idx==s])[:3]] for s in sms])
    assert rank.shape==(170,3)
    first=rank.ravel()
    more=np.setdiff1d(np.arange(1020),first)
    dt=np.diff(t,axis=0);dc=np.diff(c,axis=0)
    return idx,t,c,first,more,dt,dc

def blanks(ids,t,c):
    z=np.sort(t.ravel())
    out=[]
    for k in np.where(np.diff(z)>100000)[0]:
        a,b=z[k],z[k+1]
        across=(t[:-1]<=a)&(t[1:]>=b)
        ns=t[1:]-t[:-1]
        mhz=(np.diff(c,axis=0)[across]/ns[across])*1000
        q=int((t[1:]<=a).sum())
        out.append(dict(start_us=float(a/1000),end_us=float(b/1000),length_us=float((b-a)/1000),
            sms=len(np.unique(np.broadcast_to(ids[:,None],across.shape[1:])[np.any(across,axis=0)])),
            paths=int(across.sum()),marked_fraction=float(q/t[1:].size),
            GHz=float(np.median(mhz)/1000) if len(mhz) else None))
    return out

def profile(r):
    idx,t,c,f,m,dt,dc=probe(r)
    bins=np.arange(0,2500001,50000)
    s=t.shape[0]-1
    w=t.shape[-1]
    # Binned progress marks, assigning the entire chunk to its end. No interpolation.
    n=np.histogram(t[1:],bins)[0]
    issued=1024*32*(4//w)//s
    trend=n*issued/170/50000
    # First >100us interior interval in the union of ALL markers on one SM.
    a=[];q=[];ip=[];freq=[]
    for sm in np.unique(idx):
        sub=t[:,idx==sm,:]
        z=np.sort(sub.ravel())
        hits=np.where(np.diff(z)>100000)[0]
        if hits.size:
            k=hits[0]
            a.append(z[k]/1000)
            q.append(z[k+1]/1000)
            ip.append(np.sum(sub[1:]<=z[k])*issued)
            mask=(sub[:-1]<=z[k])&(sub[1:]>=z[k+1])
            freq.extend((dc[:,idx==sm,:][mask]/dt[:,idx==sm,:][mask]).tolist())
    d=dt[:,f];cl=dc[:,f]
    md=lambda a:np.median(a,axis=(1,2)).tolist()
    pct=lambda a:np.percentile(a,[10,50,90]).tolist() if len(a) else [None]*3
    bcoords=[]
    for lo,hi in ((50000,500000),(650000,1050000)):
        mask=(t[:-1]>=lo)&(t[1:]<hi)
        bcoords.append(float(np.median(dc[mask]/dt[mask])))
    v=np.unique(idx,return_counts=True)[1]
    return dict(key=r['key'],bins=trend.tolist(),ctas=[int(v.min()),int(v.max())],blanks=blanks(idx,t,c),
                by_440=int(np.sum(np.array(a)<=440)),by_640=int(np.sum(np.array(a)<=640)),
                step_us=md(d/1000),step_clocks=md(cl),marker_us=md(t[:,f]/1000),
                slow_segments=int((dt>100000).sum()),silent_sms=len(a),first_prev_us=pct(a),first_next_us=pct(q),
                omma_before=pct(ip),crossing_GHz=pct(freq),active_GHz=bcoords,
                span_us=float(t.max()/1000),starts_max_us=float(t[0,f].max()/1000))


def shape(p):
    # 50 to 1050 us. Fit two levels vs an affine trend, keeping long pauses.
    # Hold out one entire launch each time.
    a=np.array([q['bins'][1:21] for q in p])
    n=a.shape[1];x=np.arange(n)
    def fit(y):
        def loss(j):
            step=np.where(x<j,np.mean(y[:j]),np.mean(y[j:]))
            return float(np.square(y-step).sum()),j,step
        _,ix,z=min(loss(j) for j in range(3,n-2))
        return (ix+1)*50,z,np.polyval(np.polyfit(x,y,1),x)
    cut,z,_=fit(a.mean(0))
    errors=[];splits=[]
    for j,row in enumerate(a):
        b,s,l=fit(np.delete(a,j,axis=0).mean(0))
        splits.append(b)
        errors.append([float(np.square(row-r).mean()) for r in (s,l)])
    w=np.array(errors)
    return dict(split_us=cut,step_left=z[0],step_right=z[-1],loo_us=splits,
        step_mse=w[:,0].mean(),linear_mse=w[:,1].mean(),step_wins=int((w[:,0]<w[:,1]).sum()),
        equivalent_at_split=int(round(np.mean([sum(q['bins'][:cut//50]) for q in p])*50000)),
        left_GHz=np.median([q['active_GHz'][0] for q in p]),
        right_GHz=np.median([q['active_GHz'][1] for q in p]))
def track(R):
    result={}
    for tag in ('dual','trace32','trace128','allwarp'):
        for state in ('rest','train'):
            z=[x for x in R if x['tag']==tag and x['state']==state]
            if not z:continue
            out=fmt(z)
            result[tag+'_'+state]=out
            if tag=='dual':continue
            p=[profile(x) for x in z]
            out.update(trials=p)
            b=[u for q in p for u in q['blanks']]
            out['blank_count']=len(b)
            out['blank_all170']=sum(u['sms']==170 for u in b)
            out['blank_launches']=sum(bool(q['blanks']) for q in p)
            if tag!='trace128':out.update(model=shape(p))
            for v in ('step_us','step_clocks','marker_us','bins'):
                out[v]=np.median(np.array([q[v] for q in p]),axis=0).tolist()
            out['mean_bins']=np.mean(np.array([q['bins'] for q in p]),axis=0).tolist()
    return result
def summary():
    verify_sources('--inputs' in sys.argv)
    g=groups();validate(g)
    z={k:v for k,v in g.items() if k!='pilot'}
    result=dict(counts={k:dict(windows=len(rows),timed=sum(x['depth']*len(x['events']) for x in rows)) for k,rows in g.items()},
        formal=sum(len(a) for a in z.values()),timed=sum(x['depth']*len(x['events']) for v in z.values() for x in v),
        records={str(f.relative_to(D).as_posix()):digest(f.read_bytes()) for f in sorted([*D.glob('raw/*.json.gz'),*D.glob('extra/*.json.gz')])},
        meter=meter(),integer=int_summary(g['integer']),gaps=recovery(g['gaps']),gap_lock=read('gaps')['request_MHz'],
        scan=[dict(rounds=n,**fmt([x for x in g['scan'] if ns(x)==n])) for n in SCAN],
        steady={t:fmt(select(g['steady'],t)) for t in FP},
        formats={t:fmt(select(g['formats'],t)) for t in FP},pairs=holm(g['formats']),
        trajectory=track(g['trajectory']),extra=track(g['extra']))
    result['secondary']=secondary(result,g['gaps'])
    return result

def secondary(results,raw):
    # Exploratory, determined after inspecting the R34 data. The periods and
    # thresholds below are descriptive, not independent significance tests.
    rows=[]
    for src in ('trajectory','extra'):
        for t,v in results[src].items():
            for run in v.get('trials',[]):
                for i,x in enumerate(run['blanks']):
                    n=round(x['start_us']/412)
                    err=x['start_us']-412*n
                    rows.append(dict(probe=t,key=run['key'],order=i+1,multiple=n,error_us=err,**x))
    responses=[]
    for mode in MODES:
        byseed=lambda j,n:[r for r in raw if r['mode']==mode and key(r)==j and r['gap_us']==n]
        for n in GAPS[1:]:
            effect=[100*(tops(byseed(j,n))/tops(byseed(j,0))-1) for j in range(8)]
            responses.append(dict(mode=mode,gap_us=n,vs_zero=effect,better=sum(v>0 for v in effect)))
    return dict(blanks=rows,phase_matches=sum(abs(r['error_us'])<=2 for r in rows),
        all_170=sum(r['sms']==170 for r in rows),gap_pairs=responses)

def normalize(obj):
    if isinstance(obj,dict):return {k:normalize(v) for k,v in obj.items()}
    if isinstance(obj,list):return [normalize(v) for v in obj]
    if isinstance(obj,(float,np.floating)):return round(float(obj),8)
    if isinstance(obj,np.integer):return int(obj)
    return obj


def graph(r):
    # Standalone SVG. No external assets, no fitted or interpolated curves.
    import xml.etree.ElementTree as ET
    blue,orange,ink,muted,teal='#2257ba','#c34c1a','#12223a','#51617b','#007666'
    s=['<svg xmlns="http://www.w3.org/2000/svg" width="1240" height="918" viewBox="0 0 1240 918">',
       '<title>R34 | RTX 5090 D v2 • 400 W limit</title>',
       '<desc>Measured iteration latency, binned progress, short-run FP4 and recovery with INT32 gaps.</desc>',
       '<rect width="1240" height="918" fill="#f2f6fa"/>',
       '<g font-family="Arial, Helvetica, sans-serif">']
    def label(x,y,msg,size=16,color=ink,anchor='start',weight=400):
        s.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{color}">{msg}</text>')
    def line(x,y,X,Y,f='#dbe4ef',w=1,dash=''):
        s.append(f'<path d="M{x:.1f} {y:.1f} L{X:.1f} {Y:.1f}" stroke="{f}" stroke-width="{w}" {dash}/>')
    def panel(left,top,title,sub,xlabels,cap,ticks,series,legend,ref=None):
        s.append(f'<rect x="{left}" y="{top}" width="580" height="360" fill="white" rx="14"/>')
        label(left+24,top+33,title,21,weight=700)
        label(left+24,top+59,sub,15,muted)
        x0=left+68;x1=left+548;y0=top+111;y1=top+303
        for i,(name,col) in enumerate(legend):
            x=left+24+260*i
            line(x,top+84,x+26,top+84,col,4);label(x+35,top+89,name,15,col)
        y=lambda v:y1-(y1-y0)*v/cap
        for v in ticks:
            label(x0-10,y(v)+5,str(v),14,muted,'end')
            line(x0,y(v),x1,y(v))
        if ref is not None:
            line(x0,y(ref),x1,y(ref),teal,1.6,'stroke-dasharray="6 6"')
            label(x1-2,y(ref)-5,str(ref),13,teal,'end',700)
        for f,txt in xlabels:
            label(x0+f*(x1-x0),y1+27,txt,14,muted,'middle')
        for vals,col,centers in series:
            assert max(vals)<cap and min(vals)>=0
            xx=np.linspace(x0,x1,len(vals)) if not centers else x0+(np.arange(len(vals))+.5)*(x1-x0)/len(vals)
            path=' '.join(f'{xi:.2f},{y(v):.2f}' for xi,v in zip(xx,vals))
            s.append(f'<polyline points="{path}" fill="none" stroke="{col}" stroke-width="3" stroke-linejoin="round"/>')
            if len(vals)<=10:
                for xi,v in zip(xx,vals):
                    s.append(f'<circle cx="{xi:.2f}" cy="{y(v):.2f}" r="4.5" stroke="white" stroke-width="1" fill="{col}"/>')
    label(34,43,'R34   /   What survives the full timing window?',31,weight=700)
    label(35,74,'RTX 5090 D v2     •     400 W power limit     •     170 SMs     •     default clocks     •     sparse FP4',18,muted)
    a,b=[r['trajectory']['trace32_'+state] for state in ('rest','train')]
    names=[('After 50 ms rest',blue),('After 8 launches',orange)]
    panel(30,101,'01    Latency per 32 rounds','Median clock64 cycles (thousands)  /  chunk ending at round',
        [((i-1)/31,str(i*32)) for i in (1,8,16,24,32)],80,[0,20,40,60,80],
        [(np.array(x['step_clocks'])/1000,c,False) for x,c in [(a,blue),(b,orange)]],names)
    panel(630,101,'02    Progress across all blocks','Completed chunks as OMMA/ns/SM  /  time from first mark (µs)',
        [(i/4,str(i*500)) for i in range(5)],.8,[0,.2,.4,.6,.8],
        [(x['mean_bins'][:40],c,True) for x,c in [(a,blue),(b,orange)]],names,.415)
    panel(30,480,'03    FP4 burst vs. pooled result','Wall-clock TOPS  /  rounds per single launch, 24 trials per size',
        [(i/8,str(n)) for i,n in enumerate(SCAN)],4000,[0,1000,2000,3000,4000],
        [([z[k] for z in r['scan']],c,False) for k,c in [('peak',orange),('wall',blue)]],
        [('Fastest single launch',orange),('All trials pooled',blue)],3352)
    panel(630,480,'04    INT32 between FP4 launches','FP4 TOPS  /  requested gap (ms), eight gaps and launches per run',
        [(i/7,f'{n/1000:g}') for i,n in enumerate(GAPS)],4000,[0,1000,2000,3000,4000],
        [([z[k] for z in r['gaps']['int32']],c,False) for k,c in [('cuda',orange),('wall',blue)]],
        [('FP4 events only',orange),('Including gaps',blue)],3352)
    label(34,871,'01  First three blocks per SM, one warp per block.     02  Mean across 12 trials in 50 µs bins. A mark is not a hardware issue counter.',16,muted)
    label(34,896,'03–04  X positions are discrete test settings. The dashed lines are comparison values, not inferred limits.',16,muted)
    data='\n'.join(s+['</g></svg>',''])
    ET.fromstring(data)
    return data


if __name__=='__main__':
    if not __debug__:raise RuntimeError('Do not disable assertions')
    results=normalize(summary())
    for name,content in [('summary.json',json.dumps(results,indent=2,allow_nan=False)+'\n'),('curves.svg',graph(results))]:
        p=D/name
        if '--export' in sys.argv:p.write_bytes(content.encode())
        else:assert p.read_text('utf8')==content,name
    print('R34 OK',results['formal'],'windows',results['timed'],'timed launches + pilot and power runs')
