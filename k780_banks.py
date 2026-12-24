"""Permute synthetic K columns only inside 128-wide blocks. CPU tools + optional GPU timing."""
from pathlib import Path
from contextlib import ExitStack
import argparse,hashlib,json,gzip,random,time
import numpy as np
import k780_check as ck
def check(ok,msg):
    if not ok:raise ValueError(msg)


def digest(v):return hashlib.sha256(v).hexdigest()


def pinned():
    with gzip.open(Path(__file__).with_name('k780_bridgeA.json.gz')) as f:
        b=json.load(f)
    return b['profiles']['upstream']['module_input_sha256'],b['trace']


def all_swaps(col,perm,mask):
    # Check 8x8 alternatives simultaneously in each disjoint pair of groups.
    left=ck.LANES[ck.LANES<(ck.LANES^mask)]
    right=left^mask
    x=ck.gather(col,perm)
    a,b=x[:,left],x[:,right]
    def delta(u,v):
        h=ck.hist(u)
        mx=h.max(axis=3)
        # One removal can reduce the maximum only if the removed colour
        # is the unique largest bin. Then handle the incoming colour.
        own=np.take_along_axis(h,u.transpose(0,1,3,2),axis=3).transpose(0,1,3,2)
        incoming=np.take_along_axis(h,v.transpose(0,1,3,2),axis=3).transpose(0,1,3,2)
        unique=((h==mx[...,None]).sum(axis=3)==1)
        falling=(own==mx[:,:,None,:])&unique[:,:,None,:]
        remain=mx[:,:,None,:]-falling
        higher=incoming[:,:,None,:,:]+1
        new=np.maximum(remain[:,:,:,None,:],higher)
        diff=np.where(u[:,:,:,None,:]==v[:,:,None,:,:],0,new-mx[:,:,None,None,:])
        return (diff*ck.W).sum(axis=4,dtype=np.int32)
    score=delta(a,b)+delta(b,a).transpose(0,1,3,2)
    flat=score.reshape(len(col),len(left),64)
    i,k=np.where(flat.min(axis=-1)<0)
    which=flat.argmin(axis=-1)[i,k]
    src=i,left[k],which//8
    dst=i,right[k],which%8
    perm[src],perm[dst]=perm[dst].copy(),perm[src].copy()
    return len(i)


def build(seed):
    rng=np.random.default_rng(seed)
    rng.integers(0,64,(340,128,16),dtype=np.uint8)
    rng.integers(0,64,(640,128,16),dtype=np.uint8)
    raw=rng.integers(0,128,(65536,2,2),dtype=np.uint32)
    for i in range(2):
        r=raw[:,i]
        eq=r[:,0]==r[:,1]
        r[eq,1]=(r[eq,1]+8)%128
    x=raw.reshape(-1,128,4)
    col=(x%8).astype(np.int32)
    identity=np.broadcast_to(np.arange(128,dtype=np.int32).reshape(1,16,8),(len(col),16,8)).copy()
    result={}
    def add(tag,perm,t):
        check(np.all(np.sort(perm.reshape(-1,128),axis=1)==ck.FULL),'permutation')
        u=ck.gather(x,perm).reshape(raw.shape)
        if tag=='greedy':
            check(np.array_equal(perm,ck.place(col,True)),'baseline')
        packed=np.ascontiguousarray((u[:,:,0]+(u[:,:,1]<<16))<<4)
        if tag=='greedy' and seed==81131:
            check(digest(packed)=='bb7618eea451cb0d9d36be8f6504fe1fc286b731b00a579fd46a4484d033e06d','previous input')
        loss=ck.costs(ck.gather(col,perm))
        result[tag]=packed,dict(cost=int(loss.sum()),per_block=loss.tolist(),
                    pairs_sha256=digest(packed),cpu_ms=t*1000)
    add('raw',identity,0)
    t=time.perf_counter()
    base=ck.place(col,False)
    add('greedy',base,time.perf_counter()-t)
    for mode in ('xor15','swap64'):
        p=base.copy()
        start=time.perf_counter()
        for mask in range(1,16):
            if mode=='xor15':ck.exchange(col,p,mask)
            else:all_swaps(col,p,mask)
        add(mode,p,time.perf_counter()-start)
        check(np.all(np.array(result[mode][1]['per_block'])<=result['greedy'][1]['per_block']),'worse grouping')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--device',type=Path,help='directory created by k780_range_pack.py')
    p.add_argument('--count',type=int,choices=range(1,9),default=6)
    p.add_argument('--prepared',type=Path)
    a=p.parse_args()
    check(not a.output.exists(),'fresh output')
    sets={}
    seeds=[81131,90101,90103,90107,90113,90121,90127,90133][:a.count]
    for seed in seeds:
        if a.prepared:
            with np.load(a.prepared/(str(seed)+'.npz'),allow_pickle=False) as f:
                meta=json.loads(f['meta'].tobytes())
                sets[seed]={k:(f[k],v) for k,v in meta.items()}
                for q,v in sets[seed].values():check(digest(q)==v['pairs_sha256'],'cache')
        else:sets[seed]=build(seed)
        print(seed,[(k,v['cost'],round(v['cpu_ms'],1)) for k,(_,v) in sets[seed].items()],flush=True)
        if not a.device:
            a.output.mkdir(exist_ok=True)
            entry=sets[seed]
            np.savez(a.output/(str(seed)+'.npz'),meta=np.frombuffer(json.dumps({k:v for k,(_,v) in entry.items()}).encode(),np.uint8),
                     **{k:v for k,(v,_) in entry.items()})
    if not a.device:return
    import k780_device as d
    from k780_fixed import verify_guards,balanced
    old=json.load(gzip.open(Path(__file__).with_name('k780_bridgeA.json.gz')))
    pinned_cubin,expected=pinned()
    cub=(a.device/'upstream.cubin').read_bytes()
    check(digest(cub)==pinned_cubin==old['profiles']['upstream']['module_input_sha256'],'image hash')
    out=dict(profile=old['profiles']['upstream'],seeds=seeds,tests=[])
    rng=random.Random(84421)
    with ExitStack() as es:
        info=d.gpu()
        dev=d.Device(es)
        meter=d.Meter(es)
        check(dev.nsm==170,'target')
        out.update(gpu=info['gpu'],driver=info['driver'],idle=d.wait_idle(meter,25))
        loop=d.Loop(dev,es,cub,out['profile'])
        for seed,group in sets.items():
            with ExitStack() as sub:
                data=d.Data(dev,sub,1360,65536,seed,'greedy')
                verify=verify_guards(dev,sub,data)
                ptr={k:d.memory(dev,sub,q.nbytes,q) for k,(q,_) in group.items()}
                data.clear()
                loop.run(data)
                ref=verify().copy()
                if seed==81131:check(digest(ref)==expected,'reference')
                for tag in group:
                    data.p.pairs=ptr[tag].value
                    data.clear()
                    loop.run(data)
                    verify(ref)
                # Rotate all positions with forward/reverse orders. Keep transfer
                # and host verification outside CUDA event intervals.
                orders=balanced(rng,list(group))
                record=dict(seed=seed,reference=digest(ref),ops=data.ops,inputs={k:v for k,(_,v) in group.items()},rows=[])
                for i,order in enumerate(orders):
                    for tag in order:
                        data.p.pairs=ptr[tag].value
                        ms=loop.run(data,3)
                        record['rows'].append(dict(rep=i,name=tag,ms=ms,n=3,**meter.sample()))
                        if i==len(orders)-1:verify(ref)
                out['tests'].append(record)
                print('checked',seed,len(orders),flush=True)
        out['final']=meter.sample()
    with a.output.open('xb') as f:f.write(gzip.compress(json.dumps(out,separators=(',',':')).encode(),mtime=0))


if __name__=='__main__':main()
