"""Frozen 12-fragment trial. Build references and check compiled metadata offline."""
from pathlib import Path
import sys,hashlib,json,math
from collections import Counter
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import triple
from triple import need,canonical,digest
import protocol as old
RING='00010111'
def tag(case):
    w,order,perm,depth=case
    return 'p'+str(w)+order[0]+perm+'u'+str(depth)
def images():
    raw=(here/'compilations.json').read_bytes()
    data=json.loads(raw)
    need(len(data)==48 and [x['case'] for x in data]==triple.cases(),'scope')
    need(len(set(x['cubin_sha256'] for x in data))==39 and canonical(data)==raw,'distinct')
    arms={'q0':old.prepared()['q0']}
    for x in data:
        case=x['case'];w,mode,sequence,u=case
        name=tag(case)
        need(x['unit_sha256']==digest(triple.code(case).encode('ascii')) and name not in arms,'source')
        need(x['registers']==116 and x['stack']==x['loads']==x['stores']==0,'resources')
        loop,=x['loops']
        need(loop['mma']==12*u and len(set(loop['destinations']))==12 and loop['count']==loop['mma']+8
             and loop['pads']==2 and loop['other']==6 and loop['end']+16-loop['start']==loop['count']*16,'loop')
        need(2720*loop['mma']*(65536//u)*32768==old.OPS,'work')
        if u==32:
            arms[name]=dict(nt=32*w,grid=2720//w,blocks=16//w,reg=116,case=case,
                    image=x['cubin_sha256'],source=x['unit_sha256'],ptx=x['ptx_sha256'])
    need(len(arms)==len(set(r['image'] for r in arms.values()))==13,'maximum unroll')
    return arms
def ownership():
    # Explicit lane/fragment inversion for one three-panel group. A disjoint
    # translation by 24576 words carries this exact map to each other group.
    place=bytearray(24576)
    for wi in range(16):
        row,col=2*(wi//4),2*(wi%4)
        for lane in range(32):
            for j in range(12):
                p,g=divmod(j,4)
                for h in range(4):
                    r=(row+g//2)*16+lane//4+8*(h//2)
                    c=(col+g%2)*8+2*(lane%4)+h%2
                    idx=p*8192+r*64+c
                    need(0<=r<128 and 0<=c<64 and not place[idx],'collision')
                    place[idx]=1
                    inv=((r//32)*4+c//16,(r%8)*4+(c%8)//2,
                         4*p+2*((r//16)%2)+(c//8)%2,2*((r//8)%2)+c%2)
                    need(inv==(wi,lane,j,h),'inverse lane mapping')
    need(all(place) and 170*len(place)==old.WORDS,'coverage')
    for w in (4,8,16):
        need([(k*w+t)//16 for k in range(2720//w) for t in range(w)]==
             [i for i in range(170) for t in range(16)],'CTA mapping')
    return dict(group_words=len(place),groups=170,warps=2720,
         active_warps_requested_per_SM=16,fragments=12,outputs=old.WORDS,logical_ops=old.OPS)
def schedule(arms,seeds):
    need(len(seeds)==len(set(seeds))==11 and all(type(v) is str and 2**63<=int(v)<2**64 for v in seeds),'seeds')
    names=sorted(arms)
    plan=[['layout',0,0,k,1] for k in names]+[['warm',1,0,k,1] for k in reversed(names)]
    for n in (1,2):
        p=sorted(names,key=lambda k:digest((seeds[n]+'|'+k).encode('ascii')))
        plan.extend(['screen',n,d,k,4] for d,one in enumerate([p,p[::-1]]) for k in one)
    inputs=sorted(range(3,11),key=lambda k:digest(seeds[k].encode('ascii')))
    for offset,n in enumerate(inputs):
        seq=RING[offset:]+RING[:offset]
        for side in [offset%2,1-offset%2]:
            s=seq if not side else seq[::-1]
            full=s[-2:]+s
            plan.extend(['prime' if i<2 else 'holdout',n,side,'pick' if v=='1' else 'q0',4]
                      for i,v in enumerate(full))
    check_order(plan)
    return plan
def check_order(plan):
    need(len(plan)==238 and sum(x[4] for x in plan)==874,'volume')
    need(Counter(r[0] for r in plan)=={'layout':13,'warm':13,'screen':52,'prime':32,'holdout':128},'phases')
    seen=Counter();pos=Counter();triples={format(i,'03b') for i in range(8)}
    for j in range(78,238,10):
        a=plan[j:j+10]
        group={(r[1],r[2]) for r in a}
        need(len(group)==1 and {r[3] for r in a}=={'pick','q0'},'group')
        k,d=group.pop();seen[k,d]+=1
        z=''.join('1' if r[3]=='pick' else '0' for r in a)
        need(z[:2]==z[-2:] and {z[i:i+3] for i in range(8)}==triples,'two-prior balance')
        for i in range(8):pos[d,i,z[i:i+3]]+=1
    need(seen==Counter({(k,d):1 for k in range(3,11) for d in (0,1)}),'inputs')
    need(len(pos)==128 and max(pos.values())==1,'position')
def make(folder,provided=None):
    arms=images()
    import verify510,review,balance
    seeds=verify510.plan(10) if not provided else provided['inputs']['seeds']
    a=review.frozen()
    banned=[*a['inputs']['seeds'],*balance.frozen(a)['inputs']['seeds']]
    for file in ('oracle.json','ref510.json'):
        banned+=json.loads((old.cpu/file).read_bytes())['seeds']
    need(not set(banned)&set(seeds),'old seed')
    r,data=verify510.prepare(folder,seeds)
    r.pop('ownership')
    meta=dict(inputs=r,arms=arms,schedule=schedule(arms,seeds),shape=ownership(),
        compiled_sha=digest((here/'compilations.json').read_bytes()),device_run=False)
    if provided is not None:need(provided==meta,'reference data')
    return meta,data
if __name__=='__main__':
    need(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,'python -I -B plan12.py R36_S2')
    path=here/'targets.json'
    doc=json.loads(path.read_bytes()) if path.exists() else None
    result,_=make(Path(sys.argv[1]).resolve(),doc)
    if not path.exists() and here.name=='triplet':
        with path.open('xb') as f:f.write(canonical(result))
    need(canonical(result)==path.read_bytes(),'immutable plan')
    print('Host references',sum(r['words'] for r in result['inputs']['samples']),'words',digest(canonical(result)))
