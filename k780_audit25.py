"""CPU only. Recompute trial order, controls, operation totals, throughput and holdouts.
Run 'python -B k780_audit25.py --full' to also redo the full host products (NumPy).
"""
import gzip,hashlib,json,sys
from pathlib import Path
from statistics import median
import k780_issue as i
import k780_reg25 as reg
import k780_split25 as sp
import k780_fold25 as fold
import k780_hold25 as h
import k780_space25 as s
import k780_tile25 as t
from k780_issue import N,check,digest

DIR=Path(__file__).resolve().parent


def load(name):
    raw=(DIR/f'k780_{name}.json.gz').read_bytes()
    print(name,hashlib.sha256(raw).hexdigest())
    obj=json.loads(gzip.decompress(raw))
    check(obj['gpu']=='NVIDIA GeForce RTX 5090 D v2' and obj['driver']=='595.79','identity')
    def walk(o):
        if isinstance(o,dict):
            if 'limit' in o:check(o['limit']==400 and o['C']<70,'NVML guard')
            if 'ns' in o:check(0<o['ns']<550000000 and o['wall']>0,'time')
            for v in o.values():walk(v)
        if isinstance(o,list):
            for v in o:walk(v)
    walk(obj)
    return obj


def rate(rows,ops,count,clock='ns'):
    return ops*count*len(rows)/sum(x[clock] for x in rows)/1000


def compare(rows,keys,ops,n):
    for k in keys:
        selected=[x for x in rows if x['key']==k]
        check(all(x['n']==n for x in selected),'batch count')
        print(k,len(selected),'CUDA %.4f wall %.4f'%(rate(selected,ops,n),rate(selected,ops,n,'wall')))


def issue():
    p=load('issue')
    check(p['work']==1048576 and p['depth']==8 and N==170,'fixed work')
    rows=p['rows']
    check([(x['batch'],x['key'],x['w']) for x in rows]==list(i.schedule()),'issue order')
    for key,m in p['images'].items():
        check(digest(i.arm(*key.split('-')).encode())==m['code_sha256'],'source')
        dist=[next(k for k in range(1,33) if m['dest'][(j-k)%32]==v) for j,v in enumerate(m['src'])]
        check(len(dist)==32 and m['reuse']==dist,'register distances')
    check([(x['key'],x['w'],x['good']) for x in p['validated']]==
          [(k,w,g) for k in p['images'] for w in i.WARPS for g in (0,N*32*w)],'issue controls')
    for x in rows:
        check(x['good']==8*N*x['w']*32 and x['unique']==[N]*8 and len(x['span'])==8 and min(x['span'])>0,'lane/SM')
    for kind,mac in [('i8',8192),('fp4',32768)]:
        for w in i.WARPS:
            print(kind,w,*[round(rate([x for x in rows if x['w']==w and x['key']==kind+'-'+v],
                                        1048576*N*mac,8),3) for v in i.SHAPES])
    return p


def splits():
    p=load('split25')
    for key,(module,unit,regs) in sp.PIN.items():
        m=p['images']['packed-'+key]
        check(m['audit']['cubin_sha256']==module and m['regs']==regs and
              digest(sp.source(key,False).encode())==unit==m['audit']['unit_sha256'],'R25 pin')
    for seed in sp.CPU:sp.small(seed)
    check(p['validation']==[[seed,'packed-'+k] for seed in sp.CPU for k in sp.BASE]+
          [[seed,k] for seed in sp.SEEDS for k in p['images']],'validation list')
    rows=p['rows']
    check([(q['seed'],q['batch'],q['key']) for q in rows]==
          [(seed,j,k) for seed in sp.SEEDS for j,k in sp.order(seed)],'split order')
    compare(rows,p['images'],170*512*2621440,32)
    return p


def registers():
    p=load('reg25')
    check(p['ops']==N*3072*2621440,'reg work')
    check([(x['key'],x['seed'],x['passed']) for x in p['controls']]==
          [(k,seed,g) for seed in reg.SEEDS for k in reg.TAGS for g in (0,N*256)],'reg controls')
    rows=p['rows']
    check([(x['seed'],x['batch'],x['key']) for x in rows]==
          [(seed,b,k) for seed in reg.SEEDS for b,k in reg.plan(seed)],'reg order')
    for k in reg.TAGS:
        v=[x for x in rows if x['key']==k]
        check(all(x['passed']==16*N*256 for x in v),'reg result')
        check(digest(reg.generate(k).encode())==p['images'][k]['compile_audit']['unit_sha256'],'reg source')
        print(k,round(rate(v,p['ops'],16),3))
    return p


def folds():
    p=load('fold25')
    check(p['refs'][str(fold.r.BASE)]==fold.r.EXPECTED and p['ops']==170*160*256*16384*2,'fold')
    names=[k for k,m in p['images'].items() if m['selected']]
    chosen=min(names[1:],key=lambda k:sum(x['ns'] for x in p['pilot'] if x['key']==k))
    check(chosen==p['chosen'],'screen')
    for phase,seeds,tags,n in [('pilot',fold.PILOT,names,96),('hold',fold.HOLD,['base',chosen],192)]:
        rows=p[phase]
        check([(x['seed'],x['batch'],x['key']) for x in rows]==
              [(seed,b,k) for seed in seeds for b,k in fold.schedule(seed,tags)],'fold order')
        compare(rows,tags,p['ops'],n)
    ns=lambda k,j:sum(x['ns'] for x in rows if x['seed']==j and x['key']==k)
    print('wins',sum(ns(chosen,j)<ns('base',j) for j in fold.HOLD))


def spatial():
    p=load('space25')
    check(p['ops']==N*3072*2621440 and p['image']['sites']==[40,1280,0,0,0,0],'spatial work')
    check([x['passed'] for x in p['controls']]==[0,N*256*12]*3,'spatial controls')
    chosen=s.choose(p['pilot'])
    check(list(chosen)==p['chosen'],'selected')
    for phase,tag in [('pilot',None),('hold',chosen)]:
        rows=p[phase]
        check([(q['batch'],tuple(q['tag']),q['seed'],q['shift']) for q in rows]==list(s.plan(tag)),'spatial order')
        for q in rows:
            check(q['it']==[N*3072]*12 and q['unique']==[N]*12 and q['passed']==12*N*256,'spatial checks')
        for k in (s.ARMS if tag is None else [(0,100),tag]):
            v=[x for x in rows if x['tag']==list(k)]
            cut,a,b,c,e=s.config(*k)
            cost=median(y for x in v for y in x['mma']) if c else None
            speed=320*(c+e/(N-cut))/cost if c else None
            if tag is not None or k[1]==40 or cut in (0,N):
                print(phase,k,round(rate(v,p['ops'],12),4),round(speed,6) if speed else None)


def long_run(base,regs):
    p=load('hold25')
    for k,v in p['images'].items():
        check(v['compile_audit']==(base if k==h.FP else regs)['images'][k]['compile_audit'],'image mismatch')
    rows=p['runs']
    check([(x['batch'],x['key'],x['seed'],x['seconds']) for x in rows]==list(h.plan()),'long order')
    for x in rows:
        b=x['blocks']
        check(x['launches']==len(b)*32 and x['wall']>=b[-1][0]>=x['seconds']*1e9,'duration')
        check(all(q[0]>u and q[1]>0 and q[2]==N*256*32 and q[3]==(N if x['key']==h.FP else None)
                  for u,q in zip([0]+[v[0] for v in b],b)),'block')
    def result(k,seed=None):
        g=[x for x in rows if x['key']==k and (seed is None or x['seed']==seed)]
        n=sum(v['launches'] for v in g)
        wall=sum(v['wall'] for v in g)
        events=sum(b[1] for v in g for b in v['blocks'])
        return n,wall,h.WORK[k]*n/wall/1000,h.WORK[k]*n/events/1000
    for k in h.WORK:print(k,result(k))
    print('20% delta by seed',[(result('8',j)[2]/result('0',j)[2]-1)*100 for j in (57,71,89,101)])
    met=[x[-1] for x in rows[-1]['blocks'] if x[0]>5e9]
    print('FP4',len(met),sum(x['W'] for x in met)/len(met),sum(x['clock'] for x in met)/len(met),
          sum(bool(x['reasons']&4) for x in met),'gap',3352/result(h.FP)[2]-1)


def tiles(p):
    data=load('tile25')
    tags=[k for k,v in data['images'].items() if v['ok']]
    for k,v in data['images'].items():
        check(v['audit']['unit_sha256']==digest(t.source(k).encode()),'tile source')
        if k.startswith('grid'):check(v['audit']==p['images']['grid-'+k[4:]]['audit'],'grid control')
    total=lambda k:sum(q['ns'] for q in data['pilot'] if q['key']==k)
    best=[min((v for v in tags if not v.startswith('grid') and (v[1:]=='0')==b),key=total) for b in (True,False)]
    check(best==data['chosen'] and data['ops']==2621440*170*512,'tile choice')
    for phase,seeds,arms in [('pilot',t.PILOT,tags),('hold',t.HOLD,['grid0','grid96']+best)]:
        rows=data[phase]
        check([(v['seed'],v['batch'],v['key']) for v in rows]==
              [(seed,b,k) for seed in seeds for b,k in t.order(seed,arms)],'tile order')
        compare(rows,arms,t.OPS,t.REPEAT)
    for seed in seeds:
        print('tile seed',seed,[round(rate([x for x in rows if x['key']==k and x['seed']==seed],t.OPS,t.REPEAT),3) for k in arms])
    return data


def factors(prev):
    import k780_factor25 as f
    p=load('factor25')
    check(p['ops']==f.OPS and p['images']['111']['audit']==prev['images']['x0']['audit'],'factor anchor')
    for k,v in p['images'].items():
        q,sh=f.generate(k)
        check(digest(q.encode())==v['audit']['unit_sha256'] and sh==v['sh'],'factor source')
        if k.isdigit():
            check(bool(v['sites']['LDGSTS'])==bool(int(k[0])) and bool(v['sites']['LDSM'])==bool(int(k[1])),'instructions')
    rows=p['rows']
    check([(v['seed'],v['batch'],v['key']) for v in rows]==
          [(seed,b,k) for seed in f.SEEDS for b,k in t.order(seed,f.TAGS)],'factor order')
    compare(rows,f.TAGS,f.OPS,f.REPEAT)
    for seed in f.SEEDS:
        print(seed,[round(rate([x for x in rows if x['key']==k and x['seed']==seed],f.OPS,f.REPEAT),3) for k in f.TAGS])
    return p



def full(o):
    for seed,dig in o['references'].items():
        a,b=sp.panels(int(seed))
        check([digest(x) for x in (a,b,*sp.reference(a,b))]==dig,'full CPU reference')
        print('CPU product',seed,flush=True)


if __name__=='__main__':
    base=issue()
    p=splits()
    regs=registers()
    folds()
    spatial()
    long_run(base,regs)
    z=tiles(p)
    ablation=factors(z)
    if '--full' in sys.argv:full(p);full(z);full(ablation)
    print('PASS')
