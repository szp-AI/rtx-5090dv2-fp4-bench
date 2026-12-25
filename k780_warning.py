"""Prospective check of a late warning for K780. Default: replay only, no GPU.
Set --device OUTPUT --source PATH --nvrtc DLL --inputs DIR for new measurement.
The monitor is an offline replay of timestamps. It does not intervene in a kernel.
"""
import argparse, json, gzip
from k780_tailstudy_audit import np,ROOT,read,subset,MODES,sha,need,verify_points,schedule

SEEDS=(963011,963017,963023,963037,963043,963047,963053,963071,963077,963089)
LIMIT=716472.32 # nanoseconds, fixed from the initial 20 training launches


def classify(rows,minimum):
    # Check only if each of the first seven stamps was still absent at its deadline.
    # At the eighth stamp no positive lower estimate remains. Do not use it to alert.
    alarms=np.floor(LIMIT-minimum[:-1]).astype(np.int64)+1
    t=timeline(rows)
    first=np.where(t[:,:,:7]>alarms,alarms,np.inf).min((1,2))
    truth=t[:,:,-1].max(1)
    return first,truth


def timeline(rows):
    traces=[]
    for r in rows:
        s=np.array(r['start'])
        ns=np.array(r['ns'])
        need(s.shape==(170,) and ns.shape==(170,8) and ns.min()>0 and sum(r['mask'])==85,'stamps')
        traces.append((s[:,None]-s.min()+ns.cumsum(1))[np.array(r['mask'],bool)])
    return np.stack(traces)


def train(data):
    t=timeline(data)
    return (t[:,:,-1:]-t).min((0,1))


def score(alert,slow):
    return [int(np.sum(m)) for m in (alert&slow,alert&~slow,~alert&slow,~alert&~slow)]


def evaluate(label,rows,tr):
    first,last=classify(rows,train(tr))
    missed=last>LIMIT
    flag=np.isfinite(first)
    print(label,len(rows),'TP FP FN TN',score(flag,missed),'times (ns)',np.unique(first,return_counts=True))
    print('marker recall at 500,600,650,686 us',[score(first<=u*1000,missed)[:2] for u in (500,600,650,686)])
    print('unfinished at 686 us',score(last>686000,missed))
    print('miss ids',[(i,x['prime'],x['rep'],x['inv'],last[i]/1000) for i,x in enumerate(rows) if missed[i] and not flag[i]][:10])
    if np.any(flag&missed):
        print('lead to threshold us',np.percentile((LIMIT-first[flag&missed])/1000,[0,50,100]).round(3))
    if all('split_ms' in x for x in rows):
        event=np.array([r['split_ms'][1]*1e6 for r in rows])
        print('K780 event TP FP FN TN',score(flag,event>LIMIT),
              'disagree with marker',int(np.sum(missed!=(event>LIMIT))))
        print('event MAE from final marker us',round(np.mean(abs(event-last))/1000,4))
    leave=[score(np.isfinite(classify(rows,train(tr[:i]+tr[i+1:]))[0]),missed) for i in range(len(tr))]
    print('fixed cutoff, training minimum sensitivity',np.min(leave,0),np.max(leave,0))


def replay(new=None):
    h=read('handoff','cdd1f7cef75dddeeb9745f5a899f18812a07d6c1aff24a1063a22fb393926673')
    tr=[r for p in MODES for r in subset(h['rows'],p) if r['rep']<5]
    need(len(tr)==20 and train(tr).tolist()==[217792,186624,155456,124320,93152,62080,30976,0],'fixed')
    print('minimum ns',train(tr))
    o=read('tailstudy')
    for arm in 'AB':
        evaluate(arm,[r for b in o['batches'] if b['arm']==arm for r in b['rows']],tr)
    evaluate('reorder',read('prep')['order']['rows'],tr)
    if new:
        need(new['plan']==plan() and new['prefix']==o['prefix'] and new['images']==o['images'],'plan')
        need(new['gpu']==o['gpu'] and new['driver']==o['driver'],'system')
        verify_points([new['idle'],new['last']])
        need([b['seed'] for b in new['batches']]==list(SEEDS),'seeds')
        rows=[]
        for b in new['batches']:
            need(b['trace']==h['trace'] and b['negative']==[0]*5 and b['count']==200,'runs')
            verify_points(b['rows'])
            need([(x['rep'],x['prime'],x['inv'],x['mask']) for x in b['rows']]==list(schedule(b['seed'])),'order')
            for p in MODES:subset(b['rows'],p)
            for r in b['rows']:
                need(len(r['split_ms'])==2 and min(r['split_ms'])>0 and
                     abs(r['ms']-sum(r['split_ms']))<.001,'timing')
            rows.extend(b['rows'])
        evaluate('C',rows,tr)
        for p in MODES:evaluate('C '+p,[x for x in rows if x['prime']==p],tr)
        diagnostics(rows,tr)

def diagnostics(rows,tr):
    # Secondary analysis after collecting C. The first seven alert deadlines remain unchanged.
    from k780_tailstudy_audit import dataset,basis,predict
    first,last=classify(rows,train(tr))
    event=np.array([x['split_ms'][1]*1e6 for x in rows])
    start=np.array([x['start'] for x in rows])
    ns=np.array([x['ns'] for x in rows])
    end=start-start.min(1)[:,None]+ns.sum(2)
    err=event-end.max(1)
    missed=(last>LIMIT)&~np.isfinite(first)
    print('missed marker indices',np.flatnonzero(missed))
    print('all SMs cross cutoff',sum((end>LIMIT).all(1)),'of which missed',sum((end[missed]>LIMIT).all(1)))
    print('misses with longest eighth on every SM',sum((ns[missed].argmax(2)==7).all(1)))
    if missed.any():print('missed eighth range us',ns[missed,:,7].min()/1000,ns[missed,:,7].max()/1000)
    print('event minus all-SM span us',np.percentile(err,[0,50,95,100])/1000)
    print('event vs last treated disagreement indices',np.flatnonzero((event>LIMIT)!=(last>LIMIT)))
    print('event score if unfinished at 686 us',score(last>686000,event>LIMIT))
    for i in np.flatnonzero((last>LIMIT)!=(event>LIMIT)):
        print('index, treated, all SMs, event us',i,last[i]/1000,end[i].max()/1000,round(event[i]/1000,3))
    data=dataset(tr+rows,basis(read('historyB')['rows']))
    p,_=predict(data,np.arange(len(tr)),np.arange(len(tr),len(tr)+len(rows)))
    for name,y in [('treated',last),('event',event)]:
        errors=abs(p-y/1000)
        print('C',name,'MAE single, dual, median, nearest5')
        for q in (y>0,last<=LIMIT,last>LIMIT):print(int(q.sum()),errors[:,q].mean(1).round(3))


def plan():return sha((ROOT/'k780_warning_plan.txt').read_bytes().replace(b'\r\n',b'\n'))


def collect(a):
    import k780_tailstudy as t
    need(not a.device.exists(),'new file')
    prefix,images=t.prepare(a.source,a.nvrtc,a.inputs)
    info=t.d.gpu()
    need(info['gpu']=='NVIDIA GeForce RTX 5090 D v2' and info['driver']=='595.79','model')
    out=dict(plan=plan(),gpu=info['gpu'],driver=info['driver'],prefix=sha(prefix[0]),
             images={k:sha(v[0]) for k,v in images.items()},batches=[])
    with t.ExitStack() as es:
        meter=t.d.Meter(es)
        out['idle']=t.d.wait_idle(meter,120)
        dev=t.d.Device(es)
        need(dev.nsm==170,'SM count')
        base=t.d.Loop(dev,es,*images['upstream'])
        save=t.m.SEED
        try:
            for seed in SEEDS:
                with t.ExitStack() as sub:
                    t.m.SEED=seed
                    events=t.SplitEvents(dev,sub)
                    res=t.m.handoff(events,sub,meter,a.inputs,prefix,base)
                    need(len(events.results)==205 and len(res['rows'])==200,'event pairing')
                    for x,times in zip(res['rows'],events.results[5:]):x['split_ms']=times
                    rows=[x for x in res['rows'] if x['delay']==1600000 and x['prime'] in MODES]
                    out['batches'].append(dict(seed=seed,trace=res['trace'],negative=res['negative'],
                                               count=len(res['rows']),rows=rows))
        finally:t.m.SEED=save
        out['last']=meter.sample()
    print('GPU DONE',flush=True)
    with a.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(out,allow_nan=False,separators=(',',':')).encode(),compresslevel=3,mtime=0))
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','nvrtc','inputs','device'):p.add_argument('--'+k,type=type(ROOT))
    a=p.parse_args()
    print('protocol',plan(),flush=True)
    if a.device:replay(collect(a))
    else:replay(read('warning','f97aa7270c3b53915a97db9b1b73b69840828fa5d34f8c2dbb4df4fef9389bee')
                if (ROOT/'k780_warning.json.gz').is_file() else None)
