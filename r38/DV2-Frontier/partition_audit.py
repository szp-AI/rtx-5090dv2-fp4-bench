"""Audit measured work, equal residency limits, held-out windows and output receipts.
Default is portable Python without CUDA. The local full replay also uses NumPy.
"""
import sys,math,json,gzip,hashlib,random
from pathlib import Path
root=Path(__file__).resolve().parent
ops={'int8':2920577761280,'fp4':11682311045120}
W=2785280
best={'int8':2,'fp4':8}
def need(x,msg):
    if not x:raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(gzip.decompress(p.read_bytes()) if p.name.endswith('gz') else p.read_bytes())
def observer(a):
    s=a['samples']
    need(a['complete'] and a.get('context_seen',a.get('seen')) and len(s)>12,'monitor')
    need(all(0<b[0]-x[0]<1500 for x,b in zip(s,s[1:])),'monitor gap')
    need(all(v['limit']==400 and v['C']<65 and v['other_compute']<.5 and v['other_engines']<35
            and not v['flags']&232 for _,v in s),'health')
    for x in a['rechecks']:
        need(0<x['sample']<len(s) and x['new_noncompute_rows']>0 and 0<x['wait_ns']<350000000,'recheck')
        q=s[x['sample']][1]
        for key,name in [('other_compute','compute'),('other_engines','valid_load')]:
            need(q[key]==round(max(x[name+'_before'],x[name+'_after']),4),'recheck evidence')
    return dict(samples=len(s),rechecks=len(a['rechecks']),peak_C=max(v['C'] for _,v in s),
                max_new_mixed=max(v['new_mixed'] for _,v in s),max_other_compute=max(v['other_compute'] for _,v in s))
def images(a):
    d=read(root/'images.json')
    need(d['source']==sha(root/'locality.cu') and
            all(d['records'][k]['cubin_sha256']==a['images'][k] for k in ops),'images')
def initial(a,full=False):
    watch=observer(a)
    images(a)
    if full:
        sys.path.insert(0,str(root))
        import numpy as np
        from cohort import relations
    need(a['script']==sha(root/'partition_trial.py'),'trial script')
    spl=[1,2,4,8]
    need(a['occupancy_search'][-1]==[82944,dict(fp4=spl,int8=spl)] and
         all(list(row.values())!=[spl,spl] for n,row in a['occupancy_search'][:-1]),'capacity search')
    ref=read(root/'oracles.json')
    need(ref['program']==sha(root/'fixtures.py'),'oracle')
    expect={}
    for r in ref['records']:
        for seg in (1,128):expect[r['kind'],r['seed'],seg]=r['outputs'][str(seg)][0]
    seq=[]
    for k in ops:
        for s in [748731,297208]:
            o=spl[:]
            random.Random(s).shuffle(o)
            seq.extend((k,s,phase,p) for phase,order in [('small',o),('forward',o),
                   ('reverse',o[::-1]),('observed',o[1:]+o[:1])] for p in order)
    need(len(a['runs'])==len(seq)==64,'screen length')
    last=0
    short={}
    overlap={k:dict(anchors=0,same_sm=0,other_sm=0) for k in ops}
    for r,(k,s,phase,p) in zip(a['runs'],seq):
        need([r[n] for n in ['kind','seed','phase','requested']]==[k,s,phase,p],'screen order')
        seg=1 if phase=='small' else 128
        need(r['output']==expect[k,s,seg] and r['ops']*128==seg*ops[k] and r['shared']*p==82944 and
             r['grid']==170*p and r['nt']*p==256 and r['start_ns']>=last and
             0<r['wall_ns']<150000000,'trial')
        last=r['start_ns']+r['wall_ns']
        need(r['placement']==dict(moved=0,sms=170,coincident=170,eligible=True),'placement')
        if full:
            t=np.array(r['markers_ns'],dtype='i8');ids=np.array(r['ids'])
            need(t.shape==(1360,129 if phase=='observed' else 2) and (np.diff(t)>0).all(),'markers')
            need(ids.shape==(1360,) and np.array_equal(np.bincount(ids),np.full(170,8)),'equal SM groups')
            q=ids.reshape(-1,8//p)
            need((q==q[:,:1]).all(),'CTA membership')
            z=t[np.argsort(ids,kind='stable')].reshape(170,8,-1)
            need((z[:,:,-1].min(1)>z[:,:,0].max(1)).all(),'simultaneous residency')
            if phase=='observed':need(r['overlap']==relations(t,ids,p),'anchor statistics')
        if phase=='observed' and p>1:
            d=r['overlap']
            overlap[k]['anchors']+=d['comparable']
            overlap[k]['same_sm']+=d['other_cta_same_sm']['at_least_one']
            overlap[k]['other_sm']+=d['different_sm']['at_least_one']
        if phase in ('forward','reverse'):short.setdefault((k,p),[]).append(r['wall_ns'])
    results={}
    for k in ops:
        times={str(p):sum(short[k,p]) for p in spl}
        rates={v:4*ops[k]/(n*1000) for v,n in times.items()}
        need(all(len(short[k,p])==4 for p in spl) and int(max(rates,key=rates.get))==best[k],'winner')
        results[k]=dict(wall_ns=times,tops=rates,winner=best[k],anchors=overlap[k])
    return dict(runs=64,words=64*W,observer=watch,screen=results)
def holdout(a,full=False):
    watch=observer(a)
    images(a)
    if full:
        sys.path.insert(0,str(root))
        from steady_partition import prepare
        made={}
    need(len(a['rows'])==8 and not a['scored'] and a['groups']==16 and a['alloc']==82944,'plan')
    need(a['endpoints']['unit_sha256']==sha(root/'endpoints.cu') and
         a['endpoints']['cubin_sha256']==a['images']['endpoints'] and
         a['images']['all_words']==read(root.parent/'DV2-P0'/'pair_refs.json')['checker'],'checkers')
    need(set(a['scripts'])=={'steady_partition.py','partition_trial.py','fixtures.py','screen.py'}
            and all(sha(root/k)==v for k,v in a['scripts'].items()),'caller')
    seq=[(k,s,p) for k in ('fp4','int8') for s in [621429,905579]
         for p in ([1,best[k]] if s==621429 else [best[k],1])]
    rates={}
    windows=[]
    reads=0
    timed=0
    last=0
    reference={}
    for r,(k,s,p) in zip(a['rows'],seq):
        need([r[n] for n in ['kind','seed','requested','ops']]==[k,s,p,ops[k]],'ABBA order')
        need(last<=r['start_ns']<r['end_ns']<=a['elapsed_ns'] and r['precheck'] and r['guards'] and
            r['initial']==[1,0,0,0,0] and r['faults']==2,'precheck')
        last=r['end_ns']
        need(reference.setdefault((k,s),r['reference'])==r['reference'],'unequal arms')
        if full:
            if (k,s) not in made:made[k,s]=prepare(k,s)[4]
            need(made[k,s]==r['reference'],'oracle regeneration')
        need(r['warm']['wall_ns']+r['timed']['wall_ns']<=r['end_ns']-r['start_ns'],'interval')
        reads+=W
        for label,duration in [('warm',1500000000),('timed',21000000000)]:
            v=r[label];b=v['batches'];span=v['wall_ns']
            need(len(b)>=2 and b[-2][1]<duration<=b[-1][1]<=span and span-duration<1000000000,'first feasible stop')
            end=0
            for start,stop,ev,telemetry,c in b:
                need(end<=start<stop and start-end<500000000 and stop-start<600000000 and
                     0<ev<600000000,'batch clock')
                end=stop
                need(len(c)==5 and all(0<=m<=16 for m in c) and 16-c[0]<=sum(c[1:]),'placement counts')
                need(telemetry[2]<63 and telemetry[5]==400 and not telemetry[4]&232,'telemetry')
            need(v['after'][2]<63 and v['after'][5]==400 and not v['after'][4]&232,'health')
            cnt=16*len(b)
            reads+=cnt*W
            if label=='warm':
                need(v['energy_mJ'] is None,'warmup')
                continue
            timed+=cnt
            event=sum(x[2] for x in b)
            need(0<event<=span and v['energy_mJ']>0,'events or consumption')
            work=cnt*ops[k]
            accepted=sum(x[4][0] for x in b)
            # No excluded launches in the denominator, even if placement changes.
            energy_W=v['energy_mJ']*1e6/span
            pts=[(x[0],x[3][0]) for x in b]+[(span,v['after'][0])]
            w0=pts[0][0]*pts[0][1]
            mean_W=(w0+sum((t1-t0)*(w1+w2)/2 for (t0,w1),(t1,w2) in zip(pts,pts[1:])))/span
            windows.append(dict(kind=k,seed=s,blocks_per_sm=p,launches=cnt,correct_placement=accepted,
                wall_ns=span,event_ns=event,work=work,wall_tops=work/(1000*span),event_tops=work/(1000*event),
                counter_W=energy_W,integrated_W=mean_W,relative_difference=abs(energy_W-mean_W)/energy_W))
    need(len({r['gold'] for r in reference.values()})==4,'fresh cases')
    for k in ops:
        y={}
        for n in [1,best[k]]:
            rows=[x for x in windows if x['kind']==k and x['blocks_per_sm']==n]
            need(len(rows)==2,'arm count')
            work=sum(x['work'] for x in rows)
            y[str(n)]={t:work/(1000*sum(x[t+'_ns'] for x in rows)) for t in ['wall','event']}
        rates[k]=dict(windows_aggregated=y,change_pct=100*(y[str(best[k])]['wall']/y['1']['wall']-1),
            all_placements_eligible=all(x['launches']==x['correct_placement'] for x in windows if x['kind']==k))
    return dict(windows=windows,combined=rates,timed_launches=timed,timed_words=timed*W,
                total_checked_words=reads,observer=watch)
def audit(full=False):
    q=read(root/'partition01.json.gz')
    t=read(root/'holdout01.json.gz')
    return dict(initial=initial(q,full),heldout=holdout(t,full))
if __name__=='__main__':print(json.dumps(audit('--full' in sys.argv),indent=2))
