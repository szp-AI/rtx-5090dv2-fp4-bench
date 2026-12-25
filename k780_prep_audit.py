"""CPU verification of synthetic pair preparation, order and fusion experiments.
Python 3.10+ and NumPy. No GPU or network needed. Run from this repo.
"""
from k780_tailstudy_audit import read, np, sha, need, verify_points, ROOT, random
from itertools import product,permutations
import argparse

PREP='7d33553115b9b187914e4e072db5636b98a950626a3d1aef288fba7032494d06'
FUSE='7fd815ca9d7897a074aa3a93847f47f04bbe90c8d9d594fc4fe5a527265e01e2'
SEEDS=[[936001,936007,936013,936029],[937001,937013,937019,937031,937037,937043,937049,937061]]
FRESH=[950011,950021,950029,950039,950041,950047,950057,950063]


def reference(seed):
    # Independent scalar greedy check of every group of 128, with explicit stable buckets.
    rng=np.random.default_rng(seed)
    for n in (34*160,40*256):rng.integers(0,64,(n//16,128,16),dtype=np.uint8)
    a=rng.integers(0,128,(65536,2,2),dtype=np.uint32)
    for j in (0,1):
        eq=a[:,j,0]==a[:,j,1]
        a[eq,j,1]=(a[eq,j,1]+8)%128
    raw=((a[:,:,0]+65536*a[:,:,1])<<4).copy()
    order=[]
    weights=[10,10,16,16]
    keys=(a.reshape(-1,4)%8).tolist()
    for start in range(0,len(keys),128):
        groups=[[] for _ in range(16)]
        counts=[[[0]*8 for _ in range(4)] for _ in range(16)]
        peak=[[1]*4 for _ in range(16)]
        for i in range(start,start+128):
            cols=keys[i]
            def score(g):
                return (sum(w for j,w in enumerate(weights) if counts[g][j][cols[j]]>=peak[g][j]),
                        len(groups[g]),g)
            best=min((g for g in range(16) if len(groups[g])<8),key=score)
            groups[best].append(i)
            for j,c in enumerate(cols):
                counts[best][j][c]+=1
                peak[best][j]=max(peak[best][j],counts[best][j][c])
        for g in groups:order.extend(g)
    return sha(raw),sha(raw[order])


def prep(o,full):
    b=o['benchmark']
    tags=['original','lane128','lane64','lane32']
    for i,k in enumerate(('screen','tests')):
        records=b[k]
        need([x['seed'] for x in records]==SEEDS[i],'input set')
        group=tags if i==0 else ['original',b['winner']]
        repeats=8 if i==0 else 4
        for x in records:
            verify_points(x['rows'])
            need(len(x['rows'])==repeats*len(group)*(i+1),'rows')
            if full:need(reference(x['seed'])==(x['raw'],x['greedy']),'CPU pairs')
        for combo in range(i+1):
            vals=[]
            for x in records:
                r=[q for q in x['rows'] if q['combo']==bool(combo)]
                need(all(z['n']==(1 if combo else 32) for z in r),'batch size')
                order=np.array([[q['tag'] for q in r if q['rep']==j] for j in range(repeats)])
                need(all(sorted(x)==sorted(group) for x in order),'timing order')
                for t in group:need(((order==t).sum(0)==repeats//len(group)).all(),'balance')
                vals.append([np.mean([q['ms']*1000/q['n'] for q in r if q['tag']==t]) for t in group])
            v=np.array(vals)
            avg=v.mean(0)
            if not i:need(group[avg[1:].argmin()+1]==b['winner'],'screen winner')
            print(k,'combined',bool(combo),group,'mean us',avg.round(4),
                  'wins vs original',(v<v[:,:1]).sum(0),'rate %',(100*(avg[0]/avg-1)).round(4))


def order(o):
    rng=random.Random(937199)
    h=read('handoff')
    trial=o['order']
    need(trial['trace']==h['trace'] and trial['negative']==[0]*5 and trial['source_seed']==937061,'control')
    rows=trial['rows']
    need(len(rows)==288,'order count')
    verify_points(rows)
    slots={}
    it=iter(rows)
    for rep in range(8):
        cases=list(product(('int8','fp4'),(1,8,32)))
        rng.shuffle(cases)
        for mode,n in cases:
            mask=[0,1]*85
            rng.shuffle(mask)
            for inv in (0,1):
                names=['none','before','after']
                rng.shuffle(names)
                for pos in names:
                    r=next(it)
                    need([r[k] for k in ('rep','prime','n','inv','pos')]==[rep,mode,n,inv,pos],'order')
                    need(r['mask']==[v^inv for v in mask] and r['good']==43520,'mask')
                    t=np.array(r['split'])*1000
                    need(len(t)==(2 if pos=='none' else 3) and t.min()>0 and abs(t.sum()-1000*r['ms'])<1,'events')
                    start=np.array(r['start'])
                    prior=np.array(r['prefix'])
                    ns=np.array(r['ns'])
                    need(start.min()>=prior.max() and ns.shape==(170,8) and ns.min()>0 and
                         (prior[:,1]-prior[:,0]).min()>=1600000,'time')
                    end=(start-start.min()+ns.sum(1))/1000
                    last=end[np.array(r['mask'],bool)].max()
                    v=[t[1:].sum(),t[2 if pos=='before' else 1],t.sum(),last,last>716.47232]
                    slots.setdefault((n,pos),[]).append(v)
    for n in (1,8,32):
        none,before,after=[np.array(slots[n,k]) for k in ('none','before','after')]
        for name,x in zip(('none','before','after'),(none,before,after)):
            print(n,name,'mean post / K780 / total / treated us',x.mean(0)[:4].round(3),'slow',int(x[:,-1].sum()))
        print('before vs after rate %', (100*(after.mean(0)[:3]/before.mean(0)[:3]-1)).round(3),
              'wins',(before[:,:3]<after[:,:3]).sum(0),
              'before minus none, post us', round((before[:,0]-none[:,0]).mean(),3))


def fusion(o,full):
    need([r['seed'] for r in o['references']]==FRESH,'tasks')
    if full:
        for x in o['references']:need(reference(x['seed'])==(x['src'],x['pairs']),'fused CPU')
    need(o['image']==read('bridgeA')['profiles']['upstream']['module_input_sha256'],'matrix')
    verify_points(o['rows'])
    need(len(o['rows'])==114,'row count')
    rng=random.Random(951503)
    it=iter(o['rows'])
    for combo,tags in [(False,['original/each','lane128/each','fused/each']),
                       (True,['original/each','original/batch','fused/each','fused/batch'])]:
        perms=list(permutations(tags))
        rng.shuffle(perms)
        jobs=list(range(8))
        rng.shuffle(jobs)
        times={name:[] for name in tags}
        for rep,order in enumerate(perms):
            seq=jobs[rep%8:]+jobs[:rep%8]
            for name in order:
                r=next(it)
                need(r['tag']==name and r['rep']==rep and r['seq']==seq and r['combined']==combo and
                     r['n']==(8 if combo else 32),'permutation')
                times[name].append(r['ms']*1000/r['n'])
        base=np.array(times[tags[0]])
        # Descriptive only. The same eight synthetic inputs and GPU are reused.
        idx=np.random.default_rng(3317).integers(0,len(base),size=(30000,len(base)))
        for name in tags:
            t=np.array(times[name])
            interval=np.percentile(100*(base[idx].mean(1)/t[idx].mean(1)-1),[2.5,97.5])
            print('combined',combo,name,'mean us',round(t.mean(),4),'wins',sum(t<base),
                  'change %',round(100*(base.mean()/t.mean()-1),4),'paired interval',interval.round(4))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--full',action='store_true',help='Also rebuild the CPU pair digests on every input')
    full=p.parse_args().full
    first=read('prep',PREP)
    second=read('fuse',FUSE)
    for tag,o in [('prep',first),('fuse',second)]:
        need(o['gpu']=='NVIDIA GeForce RTX 5090 D v2' and o['driver']=='595.79','card')
        verify_points([o['idle'],o['last']])
        need(o['idle']['W']<170 and o['idle']['util']<25,'idle')
        need(sha((ROOT/('k780_'+tag+'_plan.txt')).read_bytes().replace(b'\r\n',b'\n'))==o['plan'],'plan')
    for name in ('original','lane128'):
        need(first['profiles'][name]['cubin_sha256']==second['profiles'][name]['cubin_sha256'],'code')
    prep(first,full)
    order(first)
    fusion(second,full)
    print('Verified', 'including CPU order' if full else 'recorded runs')
