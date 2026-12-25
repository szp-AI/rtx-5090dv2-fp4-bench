"""CPU-only audit of R26. Python 3.12, NumPy. Run from this checkout. No NVIDIA runtime required."""
from pathlib import Path
import base64,gzip,json,hashlib
import numpy as np
import k780_port26 as port
import k780_release26 as probe
import k780_warp26 as failed
from k780_archive26 import unpack
from k780_issue import N,check,digest

ROOT=Path(__file__).resolve().parent


def bootstrap(old,new):
    # Ratios of summed times, not averages of rates. Sample complete matched units.
    old,new=map(np.asarray,(old,new))
    check(old.shape==new.shape and old.ndim==1 and min(old.min(),new.min())>0,'pairing')
    index=np.random.default_rng(262629).integers(len(old),size=(20000,len(old)))
    gains=100*(old[index].sum(1)/new[index].sum(1)-1)
    lo,hi=np.quantile(gains,[.025,.975])
    return f'{100*(old.sum()/new.sum()-1):+.4f}% [{lo:+.4f}, {hi:+.4f}], wins {sum(old>new)}/{len(old)}'


def matrix():
    with gzip.open(ROOT/'k780_port26.json.gz','rt') as f:q=json.load(f)
    check(q['ops']==port.OPS and set(q['images'])==set(port.TAGS),'arms')
    check(q['idle']['limit']==400 and q['chosen']=='p4','baseline')
    for tag,m in q['images'].items():
        check(m['active']==1 and m['warps']==8 and m['nt']==256 and m['sites']['IMMA']==480,tag)
        check(m['module_input_sha256']==m['compile_audit']['cubin_sha256'],tag)
        check(m['smem']==96272+port.settings(tag)[1]*512,tag)
    check([(x[0],x[1]) for x in q['refs']]==[(261917,340)]+[(s,N) for s in port.PILOT]+[(s,340) for s in port.HOLD],'references')
    check(q['refs'][1][2]==port.r.EXPECTED,'CPU fingerprint')
    def work(phase,seeds,tags,tiles,depth):
        rows=q[phase]
        expected=[(seed,b,k) for seed in seeds for b,k in port.order(seed,tags)]
        check([(r['seed'],r['batch'],r['key']) for r in rows]==expected,'order')
        check(all(r['tiles']==tiles and r['n']==depth and r['meter']['limit']==400 and
                  0<r['ns'] and 0<r['wall'] for r in rows),'work')
        print(phase,len(rows)*depth,'launches')
        def total(k,s,var):return sum(r[var] for r in rows if r['seed']==s and r['key']==k)
        out={}
        for tag in tags:
            for var in ('ns','wall'):
                out[tag,var]=np.array([total(tag,s,var) for s in seeds])
            count=len(seeds)*depth*4*tiles*160*256*16384*2
            print(tag,'event and host batch TOPS',*[round(count/out[tag,k].sum()/1000,5) for k in ('ns','wall')])
        return out
    p=work('pilot',port.PILOT,port.TAGS,N,80)
    check(min(port.TAGS[1:],key=lambda k:p[k,'ns'].sum())==q['chosen'],'pilot winner')
    h=work('hold',port.HOLD,('base','p4'),340,96)
    for key in ('ns','wall'):
        print(key,bootstrap(h['base',key],h['p4',key]))
    print('held-out seeds, %',np.round(100*(h['base','ns']/h['p4','ns']-1),4))


def windows(kind):
    doc=unpack(ROOT/f'k780_{kind}26.json.xz')
    layout=kind=='layout'
    invalid=kind=='warp'
    tool=failed if invalid else probe
    rows,ids,m=doc['rows'],doc['ids'],doc['image']
    check(doc['post']==1536 and bool(doc.get('layout'))==layout and doc['idle']['limit']==400,'geometry')
    check(ids==sorted(set(ids)) and len(ids)==170 and min(ids)>=0 and max(ids)<512,'SM list')
    check(m['code_sha256']==digest(tool.source().encode()) and m['active']==1 and m['warps']==8,'source')
    check(m['compile_audit']['cubin_sha256']==m['module_input_sha256'],'module fingerprint')
    types=(0,1) if invalid else (0,1,2,3)
    check([(p,t,b) for p,t,b,ns in doc['controls'] if ns>0]==
          [(p,t,b) for p in (0,1,2) for t in types for b in (1,0)],'controls')
    if not invalid:
        check(m['module_input_sha256']=='71d9cfa33d8d1a6609e3f83bd3c6aa51d77499c7ab7d3e567eba65829b39af5a','mixed image')
        check(m['loads']==m['stores']==0 and m['regs']==60,'allocation')
        for op in ('OMMA.','IMMA.'):
            sites=[s for s in m['macs'] if s.startswith(op)]
            dest=[len({s.split(',')[0] for s in sites[j:j+32]}) for j in range(0,len(sites),32)]
            check(len(sites)==128 and dest==[8,1,8,1],op)
    planned=list(probe.layout_plan() if layout else tool.plan())
    check([tuple(r['plan']) for r in rows]==planned,'plan')
    bad=above=bad_launch=0
    out=[]
    for r in rows:
        rep,p,t,n,seed,mask,flag=r['plan']
        check(r['meter']['limit']==400 and r['ns']>0,'setting or duration')
        q=np.frombuffer(base64.b64decode(r['stamps'],validate=True),'<u4').astype(np.int64).reshape(N,8,4)
        check(q.min()==0 and np.all(np.diff(q,axis=2)>=0),'timestamps')
        error=q[:,:,1].max(1)-q[:,:,2].min(1)
        bad+=int(sum(error>0))
        above+=int(sum(error>32))
        bad_launch+=int(any(error>0))
        if invalid:continue
        check(error.max()<=0 and q.max()<=r['ns']+1024,'release or event')
        desc=(probe.layout_table if layout else probe.mapping)(ids,mask,seed,flag)[ids]
        pre=(desc&255).astype(int)
        post=(desc>>8).astype(int)
        active=((post[:,None]>>np.arange(8))&1).astype(bool)
        check(np.all(active.sum(1)==4),'tensor warp count')
        if layout:
            check(np.all(pre==mask>>4) and np.all(np.isin(pre,[15,240])),'prefix')
            check(all(int(v).bit_count()==2 for v in (pre&post)),'overlap count')
            classes=np.array([int((z>>4)|(z&15)).bit_count() for z in post])
            check(np.all(np.isin(classes,[2,4])),'layout')
            first=classes==4
            check(first.sum()==[85,85,170,0][flag],'split')
        else:
            first=post==pre
            check(first.sum()==85 and np.all(pre==mask) and np.all(first|(post==(pre^255))),'crossover')
        duration=(np.where(active,q[:,:,3],-1).max(1)-np.where(active,q[:,:,2],10**9).min(1))/1000
        out.append((r['plan'],first,duration,r['ns']/1000))
    print(kind,'launches',len(rows),'SM windows',N*len(rows),'early',bad,'>32 ns',above,'affected launches',bad_launch)
    if invalid:check((bad,above,bad_launch)==(70126,66311,576),'negative test')
    return out


def paired(raw,batch):
    # One pair of swaps restores the same 170 SM indices on either side.
    result=[]
    for i in range(0,len(raw),batch):
        group=raw[i:i+batch]
        check(len({tuple(x[0][:6]) for x in group})==1,'pair key')
        split=[x for x in group if x[0][-1]<2]
        check(len(split)==2 and np.all(split[0][1]!=split[1][1]),'SM reversal')
        same,other=[np.where(split[0][1],a[2],b[2]) for a,b in (split,split[::-1])]
        events=[x for x in group if x[0][-1]>=2]
        if batch==6:
            flags=[x[0][-1] for x in events]
            check(flags in ([2,3,3,2],[3,2,2,3]),'ABBA')
        times=[sum(x[3] for x in events if x[0][-1]==k) for k in (2,3)]
        result.append((group[0][0][:6],same,other,times))
    return tuple(np.stack(c) for c in zip(*result))


def compare():
    windows('warp')
    plan,u,v,_=paired(windows('release'),2)
    tensor=plan[:,1]<2
    for mode in range(4):
        select=tensor&(plan[:,2]==mode)
        a,b=u[select].mean(1),v[select].mean(1)
        print('mode',mode,'reuse/complement us',round(a.mean(),3),round(b.mean(),3),bootstrap(a,b))
    for mode in range(2):
        def samples(t):
            take=tensor&(plan[:,2]==t)
            return {tuple(row[[0,1,3]]):x for row,x in zip(plan[take],((u[take]+v[take])/2).mean(1))}
        eight,one=samples(mode),samples(mode+2)
        check(eight.keys()==one.keys() and len(one)==96,'chain pairs')
        print('one to eight, mode',mode,bootstrap([one[k] for k in eight],list(eight.values())))
    raw=windows('layout')
    plan,w,n,e=paired(raw,6)
    first=np.array([next(r[0][-1] for r in raw[i:i+6] if r[0][-1]>=2)==2 for i in range(0,len(raw),6)])
    for flag in (True,False):
        for mode in range(4):
            sel=((plan[:,1]<2)==flag)&(plan[:,2]==mode)
            x,y=w[sel].mean(1),n[sel].mean(1)
            a,b=e[sel].T/2
            print('matrix prefix' if flag else 'FFMA prefix','mode',mode)
            print('post wide/narrow us',round(x.mean(),3),round(y.mean(),3),bootstrap(y,x))
            print('SMs faster across conditions',sum(w[sel].mean(0)<n[sel].mean(0)))
            print('whole event wide/narrow us',round(a.mean(),3),round(b.mean(),3),bootstrap(b,a))
            effects=[100*(b[g].sum()/a[g].sum()-1) for g in (plan[sel,0]==rep for rep in range(6))]
            print('by mask, %',np.round(effects,2))
            effects=[100*(b[g].sum()/a[g].sum()-1) for g in (plan[sel,3]==k for k in (4096,5120,7168))]
            print('by pre length, %',np.round(effects,2))
            for g in (first[sel],~first[sel]):
                if g.any():print('by starting arm',int(g.sum()),round(100*(b[g].sum()/a[g].sum()-1),3))


if __name__=='__main__':
    for line in (ROOT/'K780-R26-SHA256.txt').read_text('ascii').splitlines():
        h,name=line.split()
        check(digest((ROOT/name).read_bytes())==h,name)
    matrix()
    compare()
