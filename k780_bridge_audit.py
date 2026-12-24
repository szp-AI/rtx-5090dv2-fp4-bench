"""Matched timing comparisons. CPU-only. See K780-CADENCE.md for limits."""
from k780_cadence_audit import (read, WEIGHT, OPS, need, stamps, images, telemetry, rates,
                                np, Counter, median, product)
import random


def overlap(rows,shift=0):
    regular=1.5*np.median([x['secondary']['ns'] for x in rows])
    count=[]
    eligible=all_steps=elapsed=normal=0
    for x in rows:
        for i in range(170):
            j=(i+shift)%170
            p=np.cumsum([x['primary']['start'][i]]+x['primary']['ns'][i])
            s=np.cumsum([x['secondary']['start'][j]]+x['secondary']['ns'][j])
            mask=np.diff(p)>150000
            eligible+=int(mask.sum())
            mask&=(p[1:]<=s[-1])&(p[:-1]>=s[0])
            l,r=p[:-1][mask],p[1:][mask]
            a=np.searchsorted(s,l,'left')
            b=np.maximum(a,np.searchsorted(s,r,'right')-1)
            dur=np.diff(s)
            good=dur<=regular
            n=np.r_[0,good.cumsum()]
            d=np.r_[0,(good*dur).cumsum()]
            count.extend(n[b]-n[a])
            normal+=int((d[b]-d[a]).sum())
            elapsed+=int((r-l).sum())
            all_steps+=int((b>a).sum())
    print('  offset %d, eligible %d/%d, complete %d, regular >=1 %.2f%%, median %.1f, duration %.2f%%'%(
         shift,len(count),eligible,all_steps,100*np.mean(np.asarray(count)>0),median(count),100*normal/elapsed))


def concurrent():
    same=None
    for name,nt,reps in [('solo',256,6),('one',288,6),('concurrent',384,9),
                         ('fine0',288,4),('fine1',288,4)]:
        obj=read(name)
        hashes=images(obj)
        fine=name.startswith('fine')
        labels={'int8','fp4','scalar'} if fine else set(WEIGHT)
        need(obj.get('threads',384)==nt and set(hashes)==labels,'launch type')
        need(obj.get('lead_warp',0)==int(name=='fine1'),'leader')
        if not fine:
            if same is None:same=hashes
            need(hashes==same,'co-resident code')
        need((obj['primary'],obj['main_iters'])==(128,64) and obj['secondary']*obj['scalar_iters']==192*2048,'work')
        rows=obj['rows']
        telemetry(rows)
        need(Counter((x['tag'],x['rep']) for x in rows)==Counter(product(labels,range(reps))),'repetitions')
        for x in rows:
            need(x['good']==nt*170 and len(set(x['ids']))==len(x['ids'])==170,'SM count or result')
            need(obj['negative'][x['tag']]==[4*(nt-256),4*256],'negative controls')
            for key in (['primary'] if nt==256 else ['primary','secondary']):
                a=x[key]
                need(len(a['start'])==170 and min(a['start'])>=0,'timestamp origin')
                for k in ('ns','ticks'):
                    z=np.array(a[k])
                    need(z.shape==(170,obj[key]) and z.min()>0,'non-monotone')
        for tag in sorted(labels):
            g=[x for x in rows if x['tag']==tag]
            ns=np.array([x['primary']['ns'] for x in g])
            ops=170*8*128*64*32*WEIGHT[tag]
            print(name,tag,'%.3f TOPS main work, %.3f us'%(rates(g,ops),np.median(ns)/1000))
            if fine:
                overlap(g)
                overlap(g,53)


def signature(x,factor=1.5,step=5000,center=False,partial=None):
    # Resample only the common lifetime. A gap between tiles adds no slow bin.
    tiles,parts=(1360,32) if x['tag']=='watch16' else (170,128)
    dt,_,end=stamps(x,170,tiles,parts)
    start=end-dt
    times=np.arange(max(start[:170,0]),min(end[-170:,-1]),step)
    need(len(times)>20,'coverage')
    a=[]
    threshold=factor*np.median(dt)
    for i in np.argsort(x['sm'][:170]):
        l=start[i::170].ravel()
        r=end[i::170].ravel()
        j=np.searchsorted(r,times,'right')
        a.append((l[j]<=times)&(r[j]-l[j]>threshold))
    a=np.asarray(a,dtype=float)
    common=a.mean(axis=0)
    if partial is not None:partial.append(100*np.mean((common>.05)&(common<.95)))
    if center:a-=common[None,:]
    with np.errstate(invalid='ignore',divide='ignore'):
        return np.corrcoef(a)


TRI=np.triu_indices(170,1)


def score(x,y):
    a,b=x[TRI],y[TRI]
    ok=np.isfinite(a)&np.isfinite(b)
    if ok.sum()<100 or min(a[ok].std(),b[ok].std())==0:return np.nan
    return np.corrcoef(a[ok],b[ok])[0,1]


def summary(a,b):
    v=np.array([score(i,j) for i,j in product(a,b)])
    return np.round(np.nanpercentile(v,[0,50,100]),5),int(np.isfinite(v).sum())


def bridge():
    warm=read('warm')
    first=None
    result=[]
    cases=[(m,w) for m in ('int8','fp4') for w in (1,2,3,4,8)]
    cases+=[(m,8) for m in ('h16','h32','scalar','upstream','watch16')]
    for suffix,seed in [('A',93791),('B',105019)]:
        obj=read('bridge'+suffix)
        hashes=images(obj)
        if first is None:first=hashes
        need(first==hashes and obj['trace']==warm['watch']['trace'] and obj['k780_ops']==OPS,'matched bridge')
        for n in ('upstream','watch16'):
            need(hashes[n]==warm['profiles'][n]['module_input_sha256'],'K780 binding')
        rows=obj['rows']
        telemetry(rows+obj['conditioning'])
        order=list(cases)
        rng=random.Random(seed)
        need(obj['seed']==seed and len(rows)==60 and len(obj['negative'])==13,'design')
        for r in range(4):
            rng.shuffle(order)
            need([(x['tag'],x['warps']) for x in rows if x['rep']==r]==order,'random order')
        groups={}
        for tag,w in cases:
            sel=[x for x in rows if x['tag']==tag and x['warps']==w]
            ops=OPS
            if tag in WEIGHT:
                need(all(x['good']==170*32*w for x in sel) and obj['negative'][tag+'_'+str(w)]==0,'probe output')
                need(obj['P']==128 and obj['NI']==64,'length')
                ops=170*w*128*64*32*WEIGHT[tag]
            if tag!='upstream':
                for x in sel:stamps(x,170,1360 if tag=='watch16' else 170,32 if tag=='watch16' else 128)
                if w==8:groups[tag]=sel
            print('bridge',suffix,tag,w,'%.3f TOPS'%rates(sel,ops))
        need(len({tuple(x['sm'][:170]) for x in rows if x.get('sm')})==1,'SM mapping varied')
        for factor,step in [(1.5,5000),(1.25,5000),(2,5000),(1.5,2000),(1.5,10000)]:
            sig={m:[signature(x,factor,step) for x in q] for m,q in groups.items()}
            ref=sig['watch16']
            basic=(factor,step)==(1.5,5000)
            if basic:result.append(ref)
            print('factor',factor,'grid ns',step)
            for key in sorted(WEIGHT):
                stats,n=summary(ref,sig[key])
                print(' ',key,'usable',n,'min/median/max',stats)
                if basic and key in ('int8','fp4','h16'):
                    # Randomize IDs, retain timing and within-launch pair structure.
                    rng2=np.random.default_rng(8743)
                    v=[]
                    for _ in range(100):
                        p=rng2.permutation(170)
                        v.append(score(ref[0],sig[key][0][np.ix_(p,p)]))
                    print('   first pair actual %.5f, shuffled 5/50/95'%score(ref[0],sig[key][0]),
                          np.round(np.percentile(v,[5,50,95]),5))
        print('subtract the cross-SM mean at each instant')
        centered=[signature(x,center=True) for x in groups['watch16']]
        for key,g in groups.items():
            partial=[]
            candidates=[signature(x,center=True,partial=partial) for x in g]
            stats,n=summary(centered,candidates)
            print('  ',key,'5-95%% mixed time %.3f%%'%median(partial),'usable',n,stats)
    print('K780 across A/B',summary(*result))


def run():
    bridge()
    concurrent()


if __name__=='__main__':run()
