"""CPU-only audit. Python + NumPy. No device or network access.
The per-level design follows the prior independent audit. Rows, including
zero-progress and outlying launches, are never deleted for the main fits.
"""
from pathlib import Path
import hashlib, gzip, json, random
import numpy as np

ROOT=Path(__file__).resolve().parent
IDS=np.arange(170)
MODES=('int8','fp4')
A=(910301,910313,910321,910327,910339,910349)
B=(910307,910315,910323,910331,910343,910357)
SCREEN=(912311,912317,912329,912331,912347,912353)
CONFIRM=(913301,913309,913321,913327,913339,913343)


def need(ok,tag):
    if not ok:raise ValueError(tag)


def sha(b):return hashlib.sha256(b).hexdigest()


def read(name,digest=None):
    raw=(ROOT/('k780_'+name+'.json.gz')).read_bytes()
    if digest:need(sha(raw)==digest,name+' checksum')
    return json.loads(gzip.decompress(raw))


def subset(rows,prime,test='k780'):
    group=sorted((x for x in rows if x['prime']==prime and x.get('test','k780')==test
                  and x['delay']==1600000),key=lambda x:(x['rep'],x['inv']))
    need([(x['rep'],x['inv']) for x in group]==[(i,j) for i in range(10) for j in (0,1)],'pairs')
    for x,y in zip(group[::2],group[1::2]):
        need(np.array_equal(1-np.array(x['mask']),y['mask']),'complement')
    for x in group:
        need(x['limit']==400 and x['good']==43520 and sum(x['mask'])==85 and
             set(x['mask'])=={0,1} and len(x['mask'])==170,'groups')
    return group


def basis(history):
    patterns=[]
    for first in MODES:
        for second in MODES:
            for x in subset(history,first,second):
                flags=np.array(x['mask'],bool)
                ns=np.array(x['ns'])
                need(ns.shape==(170,17),'basis')
                target=ns[:,1:].sum(1)/1000
                patterns.append(np.where(flags,target-target[flags].mean(),0))
    return np.linalg.svd(patterns,full_matrices=False)[2][:2].T


def describe(r,R):
    mask=np.array(r['mask'],bool)
    ns=np.array(r['ns'])
    start=np.array(r['start'])
    prior=np.array(r['prefix'])
    need(ns.shape==(170,8) and ns.min()>0 and np.min(r['ticks'])>0 and
         start.shape==(170,) and prior.shape==(170,2) and prior.min()==0 and
         (prior[:,1]-prior[:,0]).min()>=1600000 and start.min()>=prior.max(),'timeline')
    times=start[:,None]-start.min()+ns.cumsum(1)
    counts=np.column_stack([(times<=t).sum(1) for t in (40000,100000)])
    # No access to any unfinished segment's eventual duration.
    local=np.where(times[:,:3]<=100000,ns[:,:3]/1000,0.)
    means=np.zeros((170,2))
    spatial=means.copy()
    U=np.column_stack([np.ones(170),R])
    for j in range(5):
        tr=mask & (IDS//34!=j)
        te=mask & (IDS//34==j)
        c=np.linalg.lstsq(U[tr],counts[tr],rcond=None)[0]
        means[te]=counts[tr].mean(0)
        spatial[te]=R[te]@c[1:]
    k=counts[mask].clip(max=3)
    hist=np.concatenate([np.bincount(z,minlength=4) for z in k.T])/85.
    X=[np.column_stack((np.ones(170),local,means[:,j:],spatial[:,j:]))[mask] for j in (1,0)]
    end=times[:,-1]/1000
    last=int(np.argmax(np.where(mask,end,-np.inf)))
    return dict(single=X[0],dual=X[1],k=k[:,1],hist=hist,y=end[mask]-100,
                segment=ns[last].argmax(),progress=counts[last,1],
                untreated=end[~mask].max(),allsm=end.max(),treated=end[mask].max(),
                lead=start.min()/1000,event=r['ms']*1000,split=r.get('split_ms',[0,0])[1]*1000,
                above3=int((counts[mask,1]>3).sum()),prime=r['prime'],rep=r['rep'],inv=r['inv'])


def dataset(rows,R):
    values=[describe(x,R) for x in rows]
    return {k:np.stack([t[k] for t in values]) for k in values[0]}


def predict(data,tr,te):
    y=data['y']
    k=data['k']
    need(not np.intersect1d(tr,te).size,'leakage')
    fit=np.full((2,len(te),85),np.nan)
    for i,label in enumerate(('single','dual')):
        X=data[label]
        for c in range(4):
            take=k[tr]==c
            z=k[te]==c
            need(take.sum()>X.shape[2],'training support')
            coef=np.linalg.lstsq(X[tr][take],y[tr][take],rcond=None)[0]
            fit[i][z]=X[te][z]@coef
    need(np.isfinite(fit).all(),'fit')
    H=data['hist']
    nn=((H[te,None]-H[None,tr])**2).sum(2).argsort(axis=1,kind='stable')[:,:5]
    truth=data['treated']
    pred=np.vstack((fit.max(2)+100,np.full(len(te),np.median(truth[tr])),np.median(truth[tr[nn]],1)))
    return pred,fit


def report(data,tr,te,cut,label):
    z={k:x[te] for k,x in data.items()}
    p,fit=predict(data,tr,te)
    gap=z['treated']-100-np.where(z['k']==3,z['y'],-np.inf).max(1)
    last_k=z['k'][np.arange(len(te)),z['y'].argmax(1)]
    slow=z['treated']>cut
    e=np.abs(p-z['treated'])
    print(label,'last treated SM, longest segment index (zero-based), slow only',
          np.bincount(z['segment'][slow],minlength=8),'zero progress',sum(z['progress'][slow]==0))
    sse=((fit-z['y'])**2).sum((1,2))
    print(label,'n',len(te),'max >3',z['above3'].sum(),'MSE reduction',round(100*(1-sse[1]/sse[0]),3),
          'treated strictly later',sum(z['treated']>z['untreated']),'allSM max extra',round(max(z['allsm']-z['treated']),3))
    for mode in MODES:
        k=z['prime']==mode
        print(mode,'missed',sum(gap[k]>1e-8),'no segments at 100',sum(last_k[k]==0),'n',sum(k),
              'slow',sum(slow[k]),'MAE',e[:,k].mean(1).round(3))
    print('marker to event residue (pair) median, p95, max',
          np.percentile(z['event']-z['lead']-z['allsm'],[50,95,100]).round(3))
    groups=[('treated',z['treated'],p),('allsm',z['allsm'],p),('paired',z['event'],p+z['lead'])]
    if (z['split']>0).all():
        groups.append(('K780_event',z['split'],p))
        print('event minus allsm',np.percentile(z['split']-z['allsm'],[0,50,95,100]).round(3))
    for name,y,f in groups:
        err=abs(f-y)
        for part,keep in [('full',np.ones(len(te),bool)),('usual',~slow),('slow',slow)]:
            if not keep.any():continue
            print(name,part,keep.sum(),'MAE',err[:,keep].mean(1).round(3),'wins',sum(err[1,keep]<err[0,keep]))
    if (z['split']>0).all():
        ev=np.abs(p-z['split'])
        print('isolated event wins vs 100', (ev<ev[0]).sum(1),'p95',np.percentile(ev,95,axis=1).round(2))
        print('isolated event, per-batch MAE',ev.reshape(4,6,40).mean(2).T.round(2))
    print('p95 abs error',np.percentile(e,95,axis=1).round(3),'latency range',
          np.percentile(z['treated'],[0,50,95,100]).round(3))
    flips=[]
    loo=[]
    event_loo=[]
    for i in tr:
        test,_=predict(data,tr[tr!=i],te)
        ae=abs(test-z['treated'])
        means=ae.mean(1)
        key='-'.join(str(data[k][i]) for k in ('prime','rep','inv'))
        loo.append(means)
        if (z['split']>0).all():event_loo.append(abs(test-z['split']).mean(1))
        if (means[1]<means[0])!=(e[1].mean()<e[0].mean()):flips.append(key)
        if label=='legacy':
            print('drop',key,round(data['treated'][i],3),means[:2].round(3),'wins',sum(ae[1]<ae[0]))
    print('flips',len(flips),flips)
    if event_loo:
        a=np.asarray(event_loo)
        print('event deletion range',a.min(0).round(2),a.max(0).round(2),
              'dual wins',sum(a[:,1]<a[:,0]),'nearest wins',sum(a.argmin(1)==3))
    print('MAE deletion range',np.min(loo,0).round(2),np.max(loo,0).round(2))
    if label=='legacy':
        need(np.allclose(e.mean(1)[:2],[85.01,94.78],atol=0.005) and len(flips)==2,'replication')
    else:
        for g in np.split(np.arange(len(te)),6):
            print('batch',int(g[0]//40+1),sum(slow[g]),e[:,g].mean(1).round(2))
    return e


def schedule(seed):
    rng=random.Random(seed)
    for rep in range(10):
        cases=[(dt,p) for dt in (320000,1600000) for p in ('scalar','int8','fp4','h16','h32')]
        rng.shuffle(cases)
        for dt,p in cases:
            m=[0,1]*85
            rng.shuffle(m)
            if dt==1600000 and p in MODES:
                for inv in (0,1):yield rep,p,inv,[v^inv for v in m]


def verify_points(rows):
    for x in rows:
        need(x['limit']==400 and x['C']<70 and x['reasons']&(8|32|64|128)==0,'limit or thermal')
        need(0<x.get('ms',1)<550,'event sanity')


def forecasts(out):
    hist=read('historyB','8dd9ea49a3cace57046d1f2c3413da9c59361aabe695665071ac8e0880ec3040')
    ref=read('handoff','cdd1f7cef75dddeeb9745f5a899f18812a07d6c1aff24a1063a22fb393926673')
    old=sum((subset(ref['rows'],p) for p in MODES),[])
    extra={'A':[],'B':[]}
    if out:
        need(out['prefix']==ref['meta']['cubin_sha256'] and out['images']['watch16']==ref['image'],'prefix')
        seq=[n for i,pair in enumerate(zip(A,B)) for n in (pair[::-1] if i%2 else pair)]
        need([b['seed'] for b in out['batches']]==seq,'batch sequence')
        for b in out['batches']:
            arm=b['arm']
            need(b['seed'] in (A if arm=='A' else B) and b['negatives']==[0]*5 and
                 b['checked']==200 and b['trace']==ref['trace'],'controls')
            rows=b['rows']
            verify_points(rows)
            need([(r['rep'],r['prime'],r['inv'],r['mask']) for r in rows]==list(schedule(b['seed'])),'randomization')
            for row in rows:
                need(('split_ms' in row)==(arm=='B'),'arm')
                if arm=='B':
                    s=row['split_ms']
                    need(len(s)==2 and min(s)>0 and abs(sum(s)-row['ms'])<0.001,'event')
            for p in MODES:extra[arm].extend(subset(rows,p))
    data=dataset(old+extra['A']+extra['B'],basis(hist['rows']))
    tr=np.array([i for i,r in enumerate(old) if r['rep']<5])
    te=np.setdiff1d(np.arange(40),tr)
    y=data['treated'][tr]
    cut=np.median(y)+4*1.4826*np.median(abs(y-np.median(y)))
    need(abs(cut-716.47232)<1e-7,'threshold')
    for j in (0,20):
        k=data['k'][j:j+20]
        t=data['y'][j:j+20]
        print('original last missed',sum(np.where(k==3,t,-np.inf).max(1)<t.max(1)))
    print('threshold',cut,'columns: 100, 40+100, median, nearest5')
    report(data,tr,te,cut,'legacy')
    if out:
        for label,idx in [('A',40),('B',280)]:report(data,tr,np.arange(idx,idx+240),cut,label)


def efficiency(out):
    grid=out['grid']
    winner=grid['winner']
    bridge=read('bridgeA')
    need(all(out['images'][k]==bridge['profiles'][k]['module_input_sha256']
             for k in ('int8','fp4','upstream','watch16')),'images')
    ops=2*1360*160*256*65536
    need(ops==bridge['k780_ops'],'ops')
    for name,inputs in [('screen',SCREEN),('confirm',CONFIRM)]:
        trials=grid[name]
        grids=[170,340,680,1360] if name=='screen' else [170,winner]
        n=4 if name=='screen' else 10
        need(tuple(x['seed'] for x in trials)==inputs,'seed order')
        elapsed=[]
        for x in trials:
            need(x['ops']==ops and len(x['reference'])==64,'test')
            verify_points(x['samples'])
            verify_points(x['probes'])
            rows=x['samples']
            orders=8 if name=='screen' else 2
            need(len(rows)==orders*len(grids) and all(r['n']==n for r in rows),'counts')
            O=np.array([r['blocks'] for r in rows]).reshape(orders,-1)
            need(all(sorted(g)==sorted(grids) for g in O),'orders')
            for g in grids:need(((O==g).sum(0)==orders//len(grids)).all(),'positions')
            elapsed.append([sum(r['ms'] for r in rows if r['blocks']==g) for g in grids])
        ms=np.array(elapsed)
        rates=n*orders*ops/1e9/ms.mean(0)
        print(name,grids,'TOPS',rates.round(4),'change %',((rates/rates[0]-1)*100).round(4))
        print('paired change %',((ms[:,:1]/ms[:,1:]-1)*100).round(4))
        if name=='screen':
            need(grids[1+rates[1:].argmax()]==winner,'screen choice')
            for g in grids:
                ratios=[]
                counts=[]
                for trial in trials:
                    row,=[r for r in trial['probes'] if r['blocks']==g]
                    start=np.array(row['start'])
                    span=np.array(row['spans'])
                    sm=np.array(row['sm'])
                    need(start.shape==span.shape==sm.shape==(1360,) and span.min()>0 and
                         start.min()==0 and sm.min()>=0 and sm.max()<170,'tile spans')
                    finish=start+span
                    blocks=np.bincount(sm,minlength=170)
                    busy=np.bincount(sm,weights=span,minlength=170)
                    counts.extend(blocks)
                    for i in np.flatnonzero(blocks):
                        idx=np.flatnonzero(sm==i)
                        idx=idx[start[idx].argsort()]
                        need(np.all(start[idx[1:]]>=finish[idx[:-1]]),'overlap')
                    # Descriptive only, freezing measured service rates and ignoring gaps.
                    rate=np.divide(blocks,busy,out=np.zeros_like(busy),where=busy>0).sum()
                    ratios.append([100*(finish.max()*rate/1360-1),
                                   100*(1-busy.sum()/(170*finish.max())),
                                   (finish.max()-np.median([max(finish[sm==i]) for i in np.unique(sm)]))/1e6])
                print('markers',g,'tile range',min(counts),max(counts),
                      'frozen % / idle % / tail ms [min med max]',np.percentile(ratios,[0,50,100],axis=0).round(4))
    need([s['tag'] for s in out['steady']]==['upstream','int8','fp4'],'steady order')
    for s in out['steady']:
        name=s['tag']
        rows=s['rows']
        verify_points(rows)
        n=8 if name=='upstream' else 16
        expected=ops if n==8 else 170*8*128*64*32*(8192 if name=='int8' else 32768)
        need(s['n']==n and s['ops']==expected,'counts')
        t=np.array([x['t'] for x in rows])
        ms=np.array([x['ms'] for x in rows])
        need(np.diff(t).min()>0 and t[-2]<60<=t[-1] and t[-1]>=ms.sum()/1000,'duration')
        units=expected*n/1e12
        print(name,'reasons',np.unique([x['reasons'] for x in rows],return_counts=True),
              'median W / MHz',np.median([[x['W'],x['clock']] for x in rows],axis=0))
        print(name,'launches',n*len(rows),'event,wall TOPS',round(1000*units*len(rows)/ms.sum(),3),
              round(units*len(rows)/t[-1],3),'s',round(t[-1],4),'mean W',round(np.mean([x['W'] for x in rows]),2),
              'max C',max(x['C'] for x in rows),'max event rate',round(units*1000/ms.min(),2))
        bounds=np.r_[0,np.searchsorted(t,[10,20,30,40,50])+1,len(t)]
        elapsed=np.diff(np.r_[0,t[bounds[1:]-1]])
        print('six windows', (np.diff(bounds)*units/elapsed).round(2))


if __name__=='__main__':
    out=read('tailstudy','616659a1136ded13bb63dd2cef8ad00e732ab914a95fdeb3a1666b13ad018f01')
    need(sha((ROOT/'k780_tailstudy_plan.txt').read_bytes().replace(b'\r\n',b'\n'))==out['plan'],'plan')
    verify_points([out['idle'],out['last']])
    need(out['idle']['util']<25 and out['idle']['W']<170,'idle')
    print(out['gpu'],out['driver'])
    forecasts(out)
    efficiency(out)
