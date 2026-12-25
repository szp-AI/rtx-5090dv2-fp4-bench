"""Offline replay of 400 W K780 probes, historical controls and queue tests.
Requires NumPy. No driver, GPU, network or access to mining software.
"""
from pathlib import Path
import gzip,json,hashlib,csv,io,zipfile,base64
from collections import Counter
from itertools import permutations
import argparse
import numpy as np

ROOT=Path(__file__).resolve().parent
HASHES={
    'preindex':'cace5fa2292ebab0192a59f245ae10e42e1a3046826deff3b97b7a7821a873d0',
    'progress':'b88c7c6420931938ed7452694e3c22c18e293d45a4d825429ae36886b7c623ad',
    'barrier':'94dc52be84423a2b1beef7f0a760c063a923b2fa27dddd8a51796549d3e57f0e',
    'dispatch':'980cc380c1ec07912257026ad3161e1333f4ce57915949910e8a92a545e1495d',
    'peerwait':'a617af89b87c4fb97e1872d75ee0aadc2a25030d69556b21d44ab3c12f3309a2',
    'exit':'ea6d2dd0a1eeb5975d450fc0c37899f619a6d04e5d76ed29ce50940965b6cad7',
    'store':'d03cd3f15a4273e3423742a4343e41ef176ebfe1457f79ec55adb3f6dd2bb569',
    'operands':'f2d05d8aca4b79b12a7fb56ad7423b1a2a35e0ea0edc7f2f0f5274fa845c3020'
}
def check(ok):
    if not ok:raise ValueError('inconsistent input')
def sha(b):return hashlib.sha256(b).hexdigest()
def read(tag):
    q=(ROOT/('k780_'+tag+'.json.gz')).read_bytes()
    check(sha(q)==HASHES[tag])
    return json.loads(gzip.decompress(q))

def old():
    th=716472.32
    pieces=[]
    for tag in ['exit','store']:
        b=read(tag)
        rows=b.get('replication',b)['rows']
        a=np.array([[r['events_ns'][1],max(r['last'])-min(r['start']),
                     min(np.subtract(r['last'],r['start']))] for r in rows])
        check(len(a)==2400)
        pieces.append(a)
        print(tag,(a>th).sum(0),sum((a[:,0]>th)&(a[:,0]-a[:,1]>100000)))
    a=np.concatenate(pieces)
    e,s,_=np.maximum(a-th,0).sum(0)
    print('span excess %, clipping gain %',s/e*100,100*e/(a[:,0].sum()-e))
    o=read('operands')
    for arm in ('fixed','repeat','rotate'):
        ops=elapsed=0
        for r in o['runs']:
            if (r['tag'],r['arm'])!=('fp4',arm):continue
            work=[k for k in r['groups'] if not k['warm']]
            elapsed+=work[-1]['t']-max(k['t'] for k in r['groups'] if k['warm'])
            ops+=len(work)*o['n']*170*o['ninst']*32768
        print('prior FP4 pooled',arm,ops/elapsed/1e12)

def coarse(a):
    check(a.shape[0]==170 and np.diff(a).min()>0)
    first,last=a[:,0].max(),a[:,-1].min()
    stamps=np.unique(a[(a>=first)&(a<=last)])
    cover=np.diff(stamps)
    return np.diff(a).min(0).max(),cover.max(initial=0),list(zip(stamps[:-1][cover>300000],stamps[1:][cover>300000]))

def decoded(s):
    return np.frombuffer(base64.b64decode(s,validate=True),dtype='<u4')

def fine(t,l,r,data):
    slot=(t<=l).sum(1)-1
    check(np.all((slot>=0)&(slot<t.shape[1]-1)))
    raw=decoded(data).reshape(170,8,128)
    q=np.cumsum(raw,axis=2,dtype=np.uint32).astype(np.int64)
    start,end=(t[np.arange(170),slot+k] for k in (0,1))
    check(np.all(start<=l) and np.all(end>=r))
    check(np.diff(q).min()>=-256 and (q[:,:,0]>=start[:,None]-256).all() and
          (q[:,:,-1]<=end[:,None]+256).all())
    inside=(q>l)&(q<r)
    u=np.unique(np.r_[l,q[inside],r])
    ix=np.argmax(np.diff(u))
    a,b=u[ix:ix+2]
    # Only count complete adjacent pairs whose read before the barrier is
    # on the left and whose second sample is on the right.
    cross=((q[:,:,::2]<=a)&(q[:,:,1::2]>=b)).any(2)
    mid=((q[:,:,1:-1:2]<=a)&(q[:,:,2::2]>=b)).any(2)
    check(not np.any(cross&mid))
    return [r-l,b-a,inside.sum(),inside.any(2).any(1).sum(),cross.sum(),mid.sum(),
            cross.all(1).sum(),a-l,r-b]

def timing(o):
    rows=o['timing']['rows']
    check(len(rows)==1680 and o['timing']['negative']==[0]*10)
    summary=[]
    detail=[]
    for i,r in enumerate(rows):
        twin=rows[i^1]
        check(r['dense']+twin['dense']==1 and all(twin[k]==r[k] for k in ('seed','rep','n','prime','us','inv')))
        check(r['limit']==400 and r['pass_lanes']==43520 and abs(sum(r['events'][:2])-r['events'][2])<16)
        t=decoded(r['coarse']).reshape(170,r['n']+1).astype(np.int64)
        same,gap,candidates=coarse(t)
        summary.append([i,r['dense'],r['n'],r['seed'],same,gap,r['events'][1],r['us']])
        if not r['dense']:continue
        shots=r['detail']['snapshots']
        check(len(shots)==len(candidates))
        for (l,u),(s,e,raw) in zip(candidates,shots):
            check(l==s and u==e)
            detail.append([i,r['n'],*fine(t,l,u,raw)])
    b=np.array(summary)
    f=np.array(detail)
    for arm in (0,1):
        a=b[b[:,1]==arm]
        for n in (6,8,10,0):
            w=a[a[:,2]==n] if n else a
            print('dense, segments, n, same, gap, both, >300, us',arm,n,len(w),
                  sum(w[:,4]>400000),sum(w[:,5]>400000),sum(w[:,4:6].min(1)>400000),
                  sum(w[:,5]>300000),round(w[:,6].mean()/1000,3))
    print('time delta %',(b[b[:,1]==1,6].sum()/b[b[:,1]==0,6].sum()-1)*100)
    for k in ('wait','body','skew','release'):
        q=np.array([x['detail'][k] for x in rows if x['dense']])
        print(k,'minimum, maximum, min < -256 ns, >400 us',q[:,0].min(),q[:,1].max(),
              sum(q[:,0]<-256),sum(q[:,1]>400000))
    for th in [300000,400000,500000]:
        a=f[f[:,2]>th]
        h=f[f[:,3]>th]
        print(th,'coarse, fine, residual fraction %',len(set(a[:,0])),len(set(h[:,0])),
              h[:,3].sum()/b[b[:,1]==1,6].sum()*100)
    print('coarse >400 longest fine after adding samples')
    a=f[f[:,2]>400000]
    print(np.percentile(a[:,2:],[0,50,100],axis=0))
    print('largest residual',f[np.argmax(f[:,3])])
    return b,f

def compare(a,b):
    a,b=np.asarray(a),np.asarray(b)
    check(a.shape==b.shape and np.all(a>0) and np.all(b>0))
    idx=np.random.default_rng(774811).integers(0,len(a),(20000,len(a)))
    d=100*(a[idx].sum(1)/b[idx].sum(1)-1)
    return np.round([100*(a.sum()/b.sum()-1),*np.percentile(d,[2.5,97.5])],5),sum(a>b)

def totals(blocks,tags,base):
    def seconds(tag,metric):
        return np.array([sum(k[metric] for k in b['rows'] if k['tag']==tag) for b in blocks])
    ref=seconds(base,'ms')
    for tag in tags:
        count=0
        ops=0
        for b in blocks:
            check(b['ops']==2*1360*160*256*65536)
            rows=b['rows']
            check(all(r['limit']==400 and r['ms']>0 and r['wall']>0 for r in rows))
            ctr=Counter(k['tag'] for k in rows)
            check(set(ctr)==set(tags) and len(set(ctr.values()))==1)
            count+=b['n']*ctr[tag]
            ops+=b['ops']*b['n']*ctr[tag]
        elapsed=seconds(tag,'ms')
        host=seconds(tag,'wall')
        print(tag,count,'event, host, ratio %, CI and wins',round(ops/elapsed.sum()/1e9,4),
              round(ops/host.sum()/1e12,4),compare(ref,elapsed))

ARCHIVE_SHA='ab44f03cf1d2d353a9e5e109f18c82035aa1c260381acf3a0e6761d42eb90a1c'

def extract(archive):
    """Read only already-identified numeric fields. Never extract files to disk."""
    check(sha(archive.read_bytes())==ARCHIVE_SHA)
    with zipfile.ZipFile(archive) as z:
        files={k:h for h,k in (s.split('  ',1) for s in z.read('SHA256SUMS.txt').decode().splitlines())}
        check(len(files)==33 and all(sha(z.read(k))==v for k,v in files.items()))
        d=json.loads(gzip.decompress(z.read('phases.json.gz')))
        tab=list(csv.DictReader(io.StringIO(z.read('tables/timing.csv').decode())))
    data=d['data']
    rows=[]
    check(len(tab)==len(data['rows'])==840)
    for i,r in enumerate(data['rows']):
        n=r['segments']
        t=decoded(r['stamps']).reshape(170,6+2*n)[:,5:6+n].astype(np.int64)
        check(r['point']['limit']==400 and data['ref'][str(n)]==r['out'])
        check((coarse(t)[0]>400000)==int(tab[i]['all400']))
        t=np.ascontiguousarray(t-t.min(),dtype='<u4')
        rows.append(dict(n=n,arm=r['k'],us=r['us'],seed=r['seed'],rep=r['rep'],inv=r['inv'],
                         event_ns=round(r['matrix_ms']*1e6),coarse=base64.b64encode(t).decode('ascii')))
    return dict(archive_sha256=ARCHIVE_SHA,ref=data['ref'],rows=rows)

def previous(archive,geo):
    old840=read('preindex')
    if archive:
        check(old840==extract(archive))
        print('source archive and all 33 entries OK')
    check(old840['archive_sha256']==ARCHIVE_SHA and len(old840['rows'])==840)
    check(old840['ref']=={k:v['original'] for k,v in geo.items()})
    data=[]
    for i,r in enumerate(old840['rows']):
        t=decoded(r['coarse']).reshape(170,r['n']+1).astype(np.int64)
        s,g,c=coarse(t)
        data.append([i,r['n'],s,g])
        if i in (514,600):
            left,right=max(c,key=lambda p:p[1]-p[0])
            print('old index, same ns, gap ns, segments',i,s,g,dict(Counter((t<=left).sum(1).tolist())))
    a=np.asarray(data)
    for n in (6,8,10,0):
        y=a[a[:,1]==n] if n else a
        print('legacy segments, n, same, gap, both',n,len(y),sum(y[:,2]>400000),
              sum(y[:,3]>400000),sum(y[:,2:].min(1)>400000))


def progress(o,b,f):
    rows=o['timing']['rows']
    dense=b[b[:,1]==1]
    # f column indices: row id, segments, coarse gap, remaining gap, number of samples,
    # SMs writing inside, bracket, between brackets, fully bracketed CTAs, margins.
    large=f[f[:,2]>400000]
    h=f[f[:,3]>400000]
    check(len(set(h[:,0]))==len(h))
    hsum=h[:,3].sum()
    print('>400 coarse, smaller after adding samples, min. new samples and SMs',len(large),
          len(large)-len(h),large[:,4:6].min(0))
    print('residual ns, hypothetical gain %',hsum,100*hsum/(dense[:,6].sum()-hsum))
    for n in (6,8,10,0):
        w=h[h[:,1]==n] if n else h
        pa,pb=w[:,6:8].sum(0)
        whole=1360*len(w)
        print('segments, gaps, bracket, between, edge, all 8 in bracket',n,len(w),
              pa,pb,whole-pa-pb,w[:,8].sum())
    for k in (100000,300000,400000,10000000):
        x=[rows[i]['detail'] for i in dense[dense[:,5]<=k,0]]
        aa,bb=[sum(e[part][2] for e in x) for part in ('wait','body')]
        print('coarse <= ns, n, bracket % of warp durations',k,len(x),100*aa/(aa+bb))
    for arm in ('int8','fp4'):
        for dur in (1400,1600,1800):
            block=[r for r in rows if r['prime']==arm and r['us']==dur]
            check(len(block)==240)
            print('prefix us, mean prefix/matrix/total us',arm,dur,
                  np.round(np.mean([r['events'] for r in block],axis=0)/1000,3))

def queue(o):
    check(len(o['negative'])==10 and all(row[2]==0 for row in o['negative']))
    check(len(o['screen'])==100 and len(o['confirm'])==360)
    check(all(r['limit']==400 and r['n']==12 and r['wall']>0 and r['ms']>0
              for r in o['screen']+o['confirm']))
    for tag,unit in (('int8',8192),('fp4',32768)):
        ops=o['ops_per_launch'][tag]
        check(ops==170*8*128*64*32*unit)
        modes=['static','block','q1','q4','q16']
        def method(phase,mode):
            return [r for r in o[phase] if r['mode']==mode and r['tag']==tag]
        screen={k:sum(r['wall'] for r in method('screen',k)) for k in modes}
        winner=min(modes[2:],key=screen.get)
        check(winner==o['selection'][tag])
        print('screen',tag,{m:round(10*12*ops/t/1e12,4) for m,t in screen.items()})
        rows=[r for r in o['confirm'] if r['tag']==tag]
        seeds=sorted(set(r['seed'] for r in rows))
        check(len(seeds)==10)
        choices=['static','block',winner]
        for seed in seeds:
            v=[r['mode'] for r in rows if r['seed']==seed]
            check(sorted(tuple(v[k:k+3]) for k in range(0,18,3))==sorted(permutations(choices)))
        def paired(mode):
            return np.array([sum(r['wall'] for r in method('confirm',mode) if r['seed']==s) for s in seeds])
        for mode in choices:
            r=method('confirm',mode)
            check(len(r)==60)
            lo=min(x['minimum'] for x in r)
            hi=max(x['maximum'] for x in r)
            wall=paired(mode)
            print(tag,mode,lo,hi,'wall s, host and event TOPS, relative host %, CI and wins',
                  round(wall.sum(),5),round(60*12*ops/wall.sum()/1e12,4),
                  round(60*12*ops/sum(x['ms'] for x in r)/1e9,4),compare(paired('static'),wall))


def partitions(o):
    import random
    rows=o['timing']['rows']
    order=[]
    for seed in sorted({q['seed'] for q in rows}):
        gen=random.Random(seed)
        cells=[(n,p,u) for n in (6,8,10) for p,u in
               [('scalar',1600)]+[(p,u) for p in ['int8','fp4'] for u in [1400,1600,1800]]]
        for i in range(10):
            gen.shuffle(cells)
            for n,p,u in cells:
                bits=[0,1]*85
                gen.shuffle(bits)
                first=gen.randrange(2)
                for inv in (0,1):
                    for dense in (first^inv,1^first^inv):
                        row=rows[len(order)]
                        check((seed,i,n,p,u,inv,dense)==tuple(row[k] for k in ['seed','rep','n','prime','us','inv','dense']))
                        mask=np.array(bits)^inv
                        order.append(mask>0)
    return order


def history(o):
    pair,values=[],[]
    # Host code checked masks against every prefix kernel's sorted SM map.
    for r,mask in zip(o['timing']['rows'],partitions(o)):
        t=decoded(r['coarse']).reshape(170,-1).astype(np.int64)
        def gap(z):
            return z[mask].max()-z[~mask].max()
        values.append([('scalar','int8','fp4').index(r['prime']),r['n'],r['dense'],r['us'],
                       np.ptp(t[:,0]),gap(t[:,4]),gap(t[:,4]-t[:,0]),gap(t[:,-1])])
        pair.append(mask)
    a=np.asarray(values)
    m=np.asarray(pair).reshape(-1,4,170)
    check(np.all(m[:,0]==m[:,1]) and np.all(m[:,0]!=m[:,2]) and np.all(m[:,2]==m[:,3]))
    for p,u in [(0,1600)]+[(p,u) for p in [1,2] for u in [1400,1600,1800]]:
        f=a[(a[:,0]==p)&(a[:,3]==u)]
        check(len(f)==240)
        both=0
        for arm in (0,1):
            w=f[f[:,2]==arm,5].reshape(-1,2)
            both+=int((w.min(1)>100000).sum())
        print('treatment, duration, late T, late C, both mask orders out of 120',p,u,
              (f[:,5]>100000).sum(),(f[:,5]< -100000).sum(),both)
    for label,x in [('matrix',a[a[:,0]>0]),('scalar',a[a[:,0]==0]),('8 slots',a[(a[:,0]>0)&(a[:,1]==8)]),
                     ('sparse stamps',a[(a[:,0]>0)&(a[:,2]==0)]),('sparse stamps 8 slots',a[(a[:,0]>0)&(a[:,2]==0)&(a[:,1]==8)])]:
        print(label,'rows, start spread ns p50, p99, max',len(x),np.percentile(x[:,4],[50,99,100]).astype(int))
        for threshold in ([50000,100000,200000,300000] if label=='matrix' else [100000]):
            y=x[:,5:]
            print(threshold,'4th, adjusted duration, last, pos - neg', (y>threshold).sum(0),(y< -threshold).sum(0))

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--archive',type=Path,help='optional original graph timing archive')
    args=cli.parse_args()
    old()
    ab=read('barrier')
    f=read('progress')
    g=read('peerwait')
    geo=g['timing']['geometry']
    check(geo==f['timing']['geometry'])
    previous(args.archive,geo)
    check(f['coarse']==g['coarse']==ab['coarse'])
    for n in (6,8,10):
        a=geo[str(n)]
        s=n*64
        check(a['unique']==len({k&(s-1) for k in range(s)}))
        print('geometry',n,a['unique'],a['diff'])
    for k in ab['profiles']:
        check(ab['profiles'][k]['compile_audit']['cubin_sha256']==f['profiles'][k]['compile_audit']['cubin_sha256'])
    for k in f['profiles']:
        if k in ('dense','safeDense'):
            check(f['profiles'][k]['sass']['brackets']==g['profiles'][k]['guarded']==12)
        else:
            check(f['profiles'][k]['compile_audit']['cubin_sha256']==g['profiles'][k]['compile_audit']['cubin_sha256'])
    for tag,o in [('F',f),('G',g)]:
        print('timing',tag)
        progress(o,*timing(o))
        history(o)
    d=ab['matrix']
    tags=['upstream','at28','at32','at34','at36','at38','at40']
    check(d['winner']==min(tags[1:],key=lambda k:sum(r['ms'] for b in d['screen']
          for r in b['rows'] if r['tag']==k)))
    check(len(set(b['seed'] for b in d['screen']+d['confirm']+g['matrix']))==46)
    totals(d['screen'],tags,'upstream')
    totals(d['confirm'],['upstream',d['winner']],'upstream')
    totals(g['matrix'],('upstream','safeBase','noWrap'),'upstream')
    queue(read('dispatch'))
    print('replay complete')

if __name__=='__main__':main()
