"""Replay timing, operand and historical power comparisons. Python 3 + NumPy.
No device calls. Run with -B. Optional --evidence only reads ZIP members in memory.
"""
from pathlib import Path
import argparse, csv, gzip, hashlib, io, json, math, zipfile
from itertools import permutations
import numpy as np

ROOT = Path(__file__).resolve().parent
SUMS = {
    'tailstudy':'616659a1136ded13bb63dd2cef8ad00e732ab914a95fdeb3a1666b13ad018f01',
    'warning':'f97aa7270c3b53915a97db9b1b73b69840828fa5d34f8c2dbb4df4fef9389bee',
    'exit':'ea6d2dd0a1eeb5975d450fc0c37899f619a6d04e5d76ed29ce50940965b6cad7',
    'operands':'f2d05d8aca4b79b12a7fb56ad7423b1a2a35e0ea0edc7f2f0f5274fa845c3020',
    'store':'d03cd3f15a4273e3423742a4343e41ef176ebfe1457f79ec55adb3f6dd2bb569',
}
def require(ok):
    if not ok:raise ValueError('inconsistent evidence')

def sha(b):return hashlib.sha256(b).hexdigest()
def read(tag):
    b=(ROOT/f'k780_{tag}.json.gz').read_bytes()
    require(sha(b)==SUMS[tag])
    return json.loads(gzip.decompress(b))

def old():
    a=read('tailstudy')
    c=read('warning')
    require(a['images']==c['images'])
    for label in 'ABC':
        sets=c['batches'] if label=='C' else [b for b in a['batches'] if b['arm']==label]
        rows=[x for b in sets for x in b['rows']]
        require(len(rows)==(400 if label=='C' else 240))
        total=gross=0
        for i,r in enumerate(rows):
            end=max(t+sum(ns) for t,ns in zip(r['start'],r['ns']))
            begin=min(r['start'])
            prior=max(max(x) for x in r['prefix'])
            require(0<prior<=begin<end and r['limit']==400 and len(r['start'])==170)
            event=round((r['ms'] if label=='A' else r['split_ms'][1])*1e6)
            total+=event
            excess=event-end+(0 if label=='A' else begin)
            if excess>100000:
                gross+=excess
                lower=None if label=='A' else (excess-begin+prior)/1000
                print(label,i,'excess us, conditional lower us',excess/1000,lower)
        print(label,len(rows),'gross gaps >100us as % of event time',round(100*gross/total,5))
    for s in a['steady']:
        rows=s['rows']
        j=next(i for i,r in enumerate(rows) if r['t']>=5)
        for start in (0,j):
            points=rows[start:]
            wall=rows[-1]['t']-(rows[start-1]['t'] if start else 0)
            print(s['tag'],'from group',start,'wall TOPS, W, power flags, n',
                  round(s['ops']*s['n']*len(points)/wall/1e12,3),
                  round(np.mean([x['W'] for x in points]),2),sum(bool(x['reasons']&4) for x in points),len(points))

def boot(a,b):
    # The resampling unit is the seed, never a lane or a single CTA.
    a,b=np.asarray(a),np.asarray(b)
    ix=np.random.default_rng(33447).integers(0,len(a),(20000,len(a)))
    sample=100*(a[ix].sum(1)/b[ix].sum(1)-1)
    return np.round([100*(a.sum()/b.sum()-1),*np.percentile(sample,[2.5,97.5])],4).tolist()

def exit_pairs():
    first,second=read('exit'),read('store')
    require(first['images']['watch16']==read('warning')['images']['watch16'])
    allrows=[]
    for phase,o,start in [('D',first,921001),('E',second['replication'],923011)]:
        require(len(o['rows'])==2400 and o['negative']==[0]*10 and o['trace']==first['trace'])
        arms=[[],[]]
        for i,r in enumerate(o['rows']):
            j=r['extra']
            require(j in (0,1) and r['seed']==start+2*(i//80))
            require(r['good']==170*256 and r['limit']==400 and len(r['start'])==len(r['last'])==170)
            other=o['rows'][i^1]
            require(all(r[k]==other[k] for k in ('seed','rep','prime','inv')) and j+other['extra']==1)
            pre,e,follow,total=r['events_ns']
            require(abs(pre+e+follow-total)<16 and len(r['post'])==170*j)
            begin=min(r['start'])
            end=max(r['last'])
            last=max(r['post'] or r['last'])
            require(0<r['pre_end']<=begin<end<=last<=r['sentinel'])
            require(all(b>a for a,b in zip(r['start'],r['last'])))
            if j:require(all(b>a for a,b in zip(r['last'],r['post'])))
            local=max(b-a for a,b in zip(r['last'],r['post'] or r['last']))
            gap=e-end+begin
            lower=e-last+r['pre_end']
            upper=r['sentinel']-last
            arms[j].append(e)
            allrows.append((e,gap,last-end,lower,upper,local,j))
            if gap>100000:
                print(phase,i,r['prime'],j,'event, gap, store span*, lower, upper us',
                      [x/1000 for x in (e,gap,last-end,lower,upper)])
        seeds=[np.array(a).reshape(30,40).sum(1) for a in arms]
        print(phase,'post vs original %, seed bootstrap',boot(*seeds),'wins',int(sum(seeds[1]<seeds[0])))
    e,gap,store,low,upper,one,j=np.array(allrows).T
    flag=gap>100000
    print('total us, tail us, all gaps us',e.sum()/1000,gap[flag].sum()/1000,gap.sum()/1000)
    print('gap percentiles 50/99/max us',np.percentile(gap,[50,99,100])/1000)
    print('threshold sensitivity',[(k,int(sum(gap>1000*k))) for k in (25,50,100,150)])
    print('tail %, hypothetical gains %, tail only / all gaps',
          100*gap[flag].sum()/e.sum(),100*gap[flag].sum()/(e.sum()-gap[flag].sum()),
          100*gap.sum()/(e.sum()-gap.sum()))
    post=j==1
    late=flag & post & (low>100000)
    print('post arm, tail, late, single SM >100, critical store >100',
          int(post.sum()),int(sum(flag & post)),int(sum(late)),int(sum(one>100000)),int(sum(store>100000)))
    print('late post lower range us',low[late].min()/1000,low[late].max()/1000)
    print('post marker shift percentiles 50/99/max us',np.percentile(store[post],[50,99,100])/1000)
    r=second['replication']['rows'][310]
    dt=np.subtract(r['post'],r['last'])
    print('E310 slow SM id, number, max us',np.argmax(dt),sum(dt>100000),dt.max()/1000)
    require(len(second['long'])==16)
    tags=('upstream','barrier','warp4')
    for i,b in enumerate(second['long']):
        require(b['ops']==2*1360*160*256*65536 and b['n']==8 and b['seed']==925019+2*i)
        t=[r['tag'] for r in b['rows']]
        require(len(t)==18 and sorted(tuple(t[k:k+3]) for k in range(0,18,3))==sorted(permutations(tags)))
        require(all(r['limit']==400 and r['ms']>0 for r in b['rows']))
    for tag in tags:
        rows=[[r for r in b['rows'] if r['tag']==tag] for b in second['long']]
        ms=np.array([sum(k['ms'] for k in a) for a in rows])
        if tag=='upstream':base=ms
        ops=sum(b['ops']*b['n']*6 for b in second['long'])
        host=sum(k['host_s'] for a in rows for k in a)
        print(tag,'event TOPS, host TOPS, change % and CI, wins',
              round(ops/1e9/ms.sum(),4),round(ops/1e12/host,4),boot(base,ms),int(sum(ms<base)))

def operands():
    o=read('operands')
    require(o['ninst']==2097152 and o['n']==16 and len(o['runs'])==36)
    require(len(o['tests'])==24 and all(v[-1]==(0 if v[-2] else 170*256) for v in o['tests']))
    for tag,scale in [('int8',8192),('fp4',32768)]:
        tags=('fixed','repeat','rotate')
        data={k:[] for k in tags}
        signatures=[]
        for i in range(6):
            runs=[r for r in o['runs'] if r['tag']==tag and r['rep']==i]
            signatures.append(tuple(r['arm'] for r in runs))
            for r in runs:
                require(r['seed']==(705173,705197)[i%2])
                g=[a for a in r['groups'] if not a['warm']]
                w=[a for a in r['groups'] if a['warm']]
                require(w+g==r['groups'] and w[-1]['t']>=1.45)
                require(all(a['limit']==400 and a['good']==170*256*16 for a in w+g))
                wall=g[-1]['t']-w[-1]['t']
                require(wall>=1.55)
                warp_insts=o['ninst']*170*len(g)
                ops=warp_insts*scale*o['n']
                ticks=sum(x['cycles'] for x in g)
                ns=sum(x['ns'] for x in g)
                data[r['arm']].append([ops/1e12/wall,ops/1e9/sum(x['ms'] for x in g),
                    np.mean([x['W'] for x in g]),np.mean([x['clock'] for x in g]),
                    ticks*1000/ns,warp_insts/ticks,warp_insts/ns,
                    sum(bool(x['reasons']&4) for x in g),len(g)])
        require(sorted(signatures)==sorted(permutations(tags)))
        for arm in tags:
            v=np.array(data[arm])
            print(tag,arm,'wall, event, W, NVML, ticks MHz, per cycle, per ns',
                  np.round(v[:,:7].mean(0),6).tolist(),'flags/n',v[:,7:].sum(0).astype(int).tolist())
        a,b,c=(np.array(data[k]) for k in tags)
        print('paired repeat vs fixed W diffs',np.round(b[:,2]-a[:,2],3))
        print('paired repeat vs fixed wall %',np.round(100*(b[:,0]/a[:,0]-1),3))

def mining():
    raw=(ROOT/'k780_prl_intervals.csv').read_bytes().replace(b'\r\n',b'\n')
    require(sha(raw)=='901d631c22b2d870f67353165d528c067e6dcb05670e437cf931e93baec0c5ef')
    rows=list(csv.reader(io.StringIO(raw.decode('ascii'))))[1:]
    hi,lo=[np.array([r[1:] for r in rows if r[0]==tag],float) for tag in ('high','near400')]
    require((len(hi),len(lo))==(1203,2395))
    for a in (hi,lo):
        require(np.array_equal(a[:,0],np.arange(1,len(a)+1)) and np.all(a[:,2]>=0))
    share=2097152*2**32/1e12/60
    for a in (hi,lo,hi[-1200:],lo[:1200]):
        print('minutes, reported, accepts, effective estimate, W, SM MHz',len(a),round(a[:,1].mean(),4),
              int(a[:,2].sum()),round(a[:,2].mean()*share,4),*a[:,3:].mean(0).round(4))
    ac,bc=hi[-1200:,2].sum(),lo[:1200,2].sum()
    print('20h rate ratio, conditional Poisson approx',ac/bc,(ac/bc)*np.exp(np.array([-1,1])*1.96*math.sqrt(1/ac+1/bc)))
    z=np.cumsum(np.r_[np.zeros((1,2)),lo[:,1:3]],axis=0)
    windows=(z[1440:]-z[:-1440])/1440
    windows[:,1]*=share
    print('24h windows, min/max, best reported and best accepted rows',len(windows),
          windows.min(0),windows.max(0),windows[np.argmax(windows,axis=0)])

def archive(path):
    require(sha(path.read_bytes())=='af29775c8fdbf0a9e11354e779b5afe507b1596e0a6dc568caf31d43157af4ac')
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None)
        m=dict((k,h) for h,k in (s.split('  ',1) for s in z.read('SHA256SUMS.txt').decode().splitlines()))
        require(set(m)==set(z.namelist())-{'SHA256SUMS.txt'} and len(m)==35)
        require(all(sha(z.read(k))==v for k,v in m.items()) and m['prior60.json.gz']==SUMS['tailstudy'])
        v,w,u=[list(csv.DictReader(io.StringIO(z.read(f).decode('utf8'))))
               for f in ['dv2-launches.csv','waves-dv2-batches.csv','chunks-dv2-trials.csv']]
    counts=[sum(int(x.get('n',x.get('launches'))) for x in r) for r in [v,w,u]]
    require(counts==[3152,2736,1230] and all(float(x['limit'])==400 for x in v+w+u))
    print('archive launches, batches',counts,sum(counts),sum(map(len,(v,w,u))))
    def totals(q):return sum(float(k['ms']) for k in q)
    for tag,scale in (('int8',8192),('fp4',32768)):
        r=[k for k in w if k['group']=='hold' and k['tag']==tag]
        a,b=[[k for k in r if k['layout']==g] for g in ['split','single']]
        print(tag,'split, single, delta %',[sum(int(k['instructions']) for k in q)*scale/1e9/totals(q) for q in (a,b)],
              (totals(a)/totals(b)-1)*100)
    for part in ('screen','verify'):
        r=[k for k in u if k['phase']==part]
        a,b=[[k for k in r if k['waves']==g] for g in ['16','32']]
        print(part,'16,32,delta %',[sum(int(k['passes']) for k in g)*5440*160*256*65536*2/1e9/totals(g)
                                    for g in (a,b)],(totals(a)/totals(b)-1)*100)
        dif=[totals([k for k in a if k['seed']==s])/totals([k for k in b if k['seed']==s])-1
             for s in sorted(set(k['seed'] for k in r))]
        print('wins',sum(k>0 for k in dif),len(dif))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--evidence',type=Path)
    a=p.parse_args()
    old()
    exit_pairs()
    operands()
    mining()
    if a.evidence:archive(a.evidence)
    print('PASS')
