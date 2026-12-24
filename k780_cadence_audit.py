"""CPU-only audit for K780-CADENCE.md. Python 3.12 + NumPy, no CUDA imports.
Use --full to reconstruct all eight independent small test cases.
"""
from pathlib import Path
from collections import Counter
from itertools import permutations, product
from statistics import median
import gzip, json, sys
import numpy as np
from k780_fixed_audit import OPS, SPLIT, sha, need, compare

ROOT=Path(__file__).resolve().parent
WEIGHT=dict(int8=8192,fp4=32768,h16=4096,h32=4096,scalar=1024)


def read(name):
    f=ROOT/('k780_'+name+'.json')
    if f.exists():return json.loads(f.read_bytes())
    with gzip.open(str(f)+'.gz','rt',encoding='utf-8') as fp:return json.load(fp)


def rates(rows,ops):
    return ops*sum(v.get('launches',1) for v in rows)/1e9/sum(v['event_ms'] for v in rows)


def telemetry(rows):
    need(all(x['limit']==400 and x['C']<70 and not x['reasons']&(8|32|64|128)
             and 0<x.get('event_ms',1)<550 for x in rows),'telemetry or events')


def images(obj):
    telemetry([obj['pre'],obj['final']])
    out={}
    for name,p in obj['profiles'].items():
        meta=p.get('compile_audit',p)
        for k in ('unit_sha256','ptx_sha256','cubin_sha256'):sha(meta[k])
        need(p['module_input_sha256']==meta['cubin_sha256'],'binary binding')
        out[name]=p['module_input_sha256']
    return out


def sign():
    old=read('idle_mix')['profiles']
    obj=read('sign')
    telemetry([obj['pre'],obj['final']])
    need(obj['blocks']==1360 and obj['threads']==128,'sign geometry')
    names={n for n,m in old.items() if m['inst'] in ('s8','u8','u8k16','dp4a')}
    need(set(obj['checks'])==names and len(names)==16,'sign coverage')
    for n,m in obj['checks'].items():
        need(m['sha256']==old[n]['module_input_sha256'],'sign image')
        signed=old[n]['inst']=='s8'
        def unpack(a):
            return [v-256 if signed and v>=128 else v for v in a.to_bytes(4,'little')]
        seq=[]
        for swap,ok in product([0,1],[True,False]):
            a,b=obj['vectors']['s8' if signed==ok else 'u8']
            if swap:a,b=b,a
            dot=sum(x*y for x,y in zip(unpack(a),unpack(b)))
            need((dot==2017)==ok,'high-bit control')
            seq.append([swap,dot,174080 if ok else 0])
        need(seq==m['observed'],'sign results')
    print('sign: 16 matched images, 32 positive and 32 negative controls')


def stamps(x,g,tiles,parts):
    n=np.asarray(x['ns'],dtype=np.int64)
    c=np.asarray(x['ticks'],dtype=np.int64)
    start=np.asarray(x['start'],dtype=np.int64)
    sm=np.asarray(x['sm'])
    need(n.shape==c.shape==(tiles,parts) and n.min()>0 and c.min()>0,'stamp delta')
    need(sm.shape==start.shape==(tiles,) and start.min()>=0 and x['moves']==0,'stamp shape or migration')
    need(len(set(sm))==g and np.all(sm.reshape(-1,g)==sm[:g]),'SM assignments')
    end=start[:,None]+np.cumsum(n,axis=1)
    need(np.all(end[:-g,-1]<=start[g:]),'overlapping tiles')
    return n,c,end


def cadence(group,g,tiles,parts):
    arrays=[stamps(v,g,tiles,parts) for v in group]
    n,c,end=map(np.stack,zip(*arrays))
    mid=np.median(n)
    slow=n>1.5*mid
    def reorder(a):
        return a.reshape(len(group),-1,g,parts).transpose(0,2,1,3).reshape(len(group)*g,-1)
    spacing=[]
    for dt,finish in zip(reorder(n),reorder(end)):
        mask=(dt>1.5*mid).astype(int)
        left=np.where(np.diff(mask,prepend=0)==1)[0]
        right=np.where(np.diff(mask,append=0)==-1)[0]
        center=(finish[left]-dt[left]+finish[right])/2
        spacing.extend(np.diff(center)/1000)
    mhz=c*1000/n
    print('  step %.3f us, slow %.2f%%, excess %.2f%%, MHz slow/other %.2f/%.2f'%(
          mid/1000,100*slow.mean(),100*(n[slow]-mid).sum()/n.sum(),
          np.median(mhz[slow]),np.median(mhz[~slow])))
    print('  gaps',len(spacing),'quartiles us',np.round(np.percentile(spacing,[25,50,75]),3),
          '900-1100 us %.2f%%'%(100*np.mean(np.abs(np.array(spacing)-1000)<=100)))


def main():
    sign()
    obj=read('scope')
    old=read('idle_fixed')
    warm=read('warm')
    grid=read('grid')
    hashes=images(obj)
    need(len(hashes)==12 and len(obj['builds'])==17,'scope images')
    for x in (warm,grid):
        need(x['upstream']==obj['upstream'] and x['SMs']==obj['SMs']==170,'target')
        need(all(hashes[k]==v for k,v in images(x).items()),'K780 binary')
    for r in old['verify']:need(obj['verify'][str(r['K'])+'_0']==r['digest'],'previous digest')
    need(obj['verify']==warm['verify'] and len(obj['verify'])==8,'small traces')
    if '--full' in sys.argv:
        from k780_cpu_full import references
        need(obj['verify']==references(),'independent CPU check')
        print('CPU matches all eight traces')
    codes=set()
    for k,h in zip(('318','414','434'),('4dbf176952e3','2305fc9af4c5','8426cdff84c0')):
        m=obj['profiles']['slots'+k]
        codes.add(m['code_sha256'])
        prior=old['profiles'][SPLIT+'_'+h]
        need(m['text_sha256']==prior['text_sha256'] and
             m['module_input_sha256']==prior['module_input_sha256'],'split image')
        need([m[n] for n in ['regs','smem','stores','loads','active','warps']]==[126,39936,0,0,2,16],'resources')
    need(len(codes)==1,'same split source')
    tests=obj['tests']
    expected=Counter(product([81701,81707,81713,81721,81727,81737],
                              [tuple(sorted(v)) for v in obj['groups']]))
    need(Counter((t['seed'],tuple(sorted(set(x[1] for x in t['rows'])))) for t in tests)==expected,'groups')
    need(len({(t['seed'],t['trace']) for t in tests})==6,'same stage results')
    need(sum(x[3] for t in tests for x in t['rows'])==1548,'launch count')
    compare(tests,obj['profiles'])
    for r in (obj,warm):
        w=r['watch']
        need(w['ops']==2*w['tiles']*160*256*w['k'] and w['k']==65536,'watch size')
        group=w['rows']
        names=['upstream','watch16','watch32']
        telemetry(group+w.get('warmup',[]))
        need(Counter(tuple(x['name'] for x in group if x['rep']==rep) for rep in range(6))==
             Counter(permutations(names)) and len(group)==18,'watch orders')
        for tag in names:
            q=[x for x in group if x['name']==tag]
            print('watch',w['tiles'],tag,'%.3f TOPS'%rates(q,w['ops']))
            if tag!='upstream':cadence(q,170,w['tiles'],512//int(tag[5:]))
    need(len(warm['watch']['warmup'])==60 and grid['trace']==warm['watch']['trace'] and
         grid['ops']==warm['watch']['ops']==OPS,'grid workload')
    need([x['grid'] for x in grid['rows']]==[34,85,170,170,85,34],'grid sweep')
    for g in [34,85,170]:
        rows=[v for v in grid['rows'] if v['grid']==g]
        q=[x for v in rows for x in v['samples']]
        telemetry(rows+q+[x for v in rows for x in v['conditioning']])
        need(len(q)==36 and all(x['launches']==g//34 for x in q),'grid coverage')
        rate=rates(q,OPS)
        print('grid',g,'%.4f TOPS, %.4f/SM, %.3f W'%(rate,rate/g,median(v['W'] for v in q)),
              'flags',Counter(v['reasons'] for v in q))
        cadence(rows,g,1360,32)


if __name__=='__main__':
    main()
    from k780_bridge_audit import run
    run()
