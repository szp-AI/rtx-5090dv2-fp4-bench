"""CPU schedule model for the fixed kernel780 default P0..P7 positions.
No CUDA calls. Models Pair IDs, two stages, fragment production and integer products.
This does not emulate PTX, warp barriers, proof generation or device timing.
"""
import json
import sys
from pathlib import Path
import numpy as np

K_VALUES = (8192,16384,32768,65536)
P = (5,10,12,14,25,27,29,31)

def require(test, reason):
    if not np.all(test):
        raise AssertionError(reason)

def producers():
    """Check shared fragments written by the 8 warps and subsequently read."""
    writers = []
    users = []
    for warp in range(8):
        wr,wc = divmod(warp,4)
        writers.extend((5*wr+wc, 10+wc*4+2*wr, 11+wc*4+2*wr))
        if warp in (0,5):
            writers.append(5*wr+4)
        # A fragments 0..9, B fragments 10..25. Each warp consumes 5 A and 4 B.
        users.extend(range(wr*5,wr*5+5))
        users.extend(range(10+wc*4,14+wc*4))
    require(sorted(writers)==list(range(26)), 'multiple or missing producers')
    require([users.count(x) for x in range(26)]==[4]*10+[2]*16,'fragment coverage')

def schedule(k, depth, pl, fault=False):
    S=k//32
    require(k in K_VALUES and depth in (3,4) and 0<=pl<35,'profile')
    # Stage 0 is prepared already. rr[0,1] hold two fragments for stage 1.
    stage=[0,None]
    rr=[(1,0),(1,1)]
    c,n,nn=1,2,3
    fetched=list(range(depth))
    order=[]
    for s in range(S):
        require(stage[s%2]==s,'consumer stage')
        order.append(stage[s%2])
        store,issue=s+1<S,s+2<S
        last=s>=S-4
        fetch = depth==4 or not last or s%4==0
        require(depth==4 or fetch==(s+3<S),'tail peeling')
        future=None
        out=[]
        for pp in range(35):
            # 35 main MMA slots. B pairs 0 and 1 must be consumed before overwrite.
            if store:
                if pp in (P[0],P[2],P[4],P[5]):
                    q=(P[0],P[2],P[4],P[5]).index(pp)
                    if q in (1,2):
                        require(pp>=q*10,'early B overwrite')
                    require(rr[q%2]==(s+1,q),'source fragment')
                    out.append(rr[q%2])
                if pp==P[1]: rr[0]=(c,2)
                if pp==P[3]: rr[1]=(c,3)
            if pp==pl and fetch:
                future=((s+4)&(S-1)) if depth==4 else s+3
                if fault and s==0: future=2
                require(0<=future<S,'prefetch out of range')
                fetched.append(future)
            if issue and pp==P[6]: rr[0]=(n,0)
            if issue and pp==P[7]: rr[1]=(n,1)
        if store:
            require(out==[(s+1,q) for q in range(4)],'fragment order')
            stage[(s+1)%2]=out[0][0]
        if depth==4:
            c,n,nn=n,nn,future
        else:
            c,n=n,future
        # Five deferred MMAs use the current A set and last B column after the barrier.
    expected=list(range(S))+(list(range(4)) if depth==4 else [])
    require(fetched==expected,'prefetch stream')
    require(order==list(range(S)),'stage order')
    # The same 32 lanes supply every Pair vector at both prefetch distances.
    offsets=np.arange(S,dtype=np.uint32)[:,None]*32+np.arange(32,dtype=np.uint32)
    require(offsets.reshape(-1)==np.arange(k),'rematerialized index')
    return order,len(fetched)

def matrix(rng,k,order):
    # Independent 16x8 reference at all K128 checkpoints. Keep values in int32 range.
    a=rng.integers(0,129,(k//32,16,32),dtype=np.int32)
    b=rng.integers(0,129,(k//32,32,8),dtype=np.int32)
    test=(a[order] @ b[order]).cumsum(axis=0,dtype=np.int32)[3::4]
    x=a.reshape(-1,4,16,32).transpose(0,2,1,3).reshape(-1,16,128)
    y=b.reshape(-1,128,8)
    ref=(x.astype(np.int64) @ y.astype(np.int64)).cumsum(axis=0)
    require(test==ref,'integer matrix product')
    return len(test)

def validate(rows):
    all_pl=[r for r in rows if r['name']=='placement']
    scans=sorted(set(r.get('scan',1) for r in all_pl))
    require(scans and scans==list(range(1,len(scans)+1)),'non-contiguous scans')
    require(len(rows)==18+35*len(scans),'incomplete sweep')
    for s in scans:
        require(sorted(r['pl'] for r in all_pl if r.get('scan',1)==s)==list(range(35)),'missing PL')
    picked=[x for x in rows if x['name']=='candidate' and x['sink']=='write' and x['ptxas']=='-O1'][0]
    require(picked['pl']==14,'unexpected candidate')
    if 'scan' in picked:
        for r in rows:
            require('-no-cache' in r['options'] and r['cubin_bytes']>0,'compile record')
            for k in ['unit_sha256','ptx_sha256','cubin_sha256']:
                require(len(r[k])==64 and len(bytes.fromhex(r[k]))==32,'missing digest')
        for pl in range(35):
            require(len({r['unit_sha256'] for r in all_pl if r['pl']==pl})==1,'source drift')
        require(all(r['unit_sha256']==picked['unit_sha256'] for r in all_pl if r['pl']==14),'PL14 input drift')
    else:
        require({**all_pl[14], 'name':'candidate'}==picked,'historical candidate mismatch')
    pairs=set()
    for r in rows:
        c=r['counts']
        require(c['IMMA']==160 and c['BAR']==4,'incomplete steady loop')
        require(r['slots']==1+(int(r['loop_end'],16)-int(r['loop_start'],16))//16,'slot count')
        if r['name'] in ('candidate','upstream') and r['ptxas']=='-O1':
            pairs.add((r['name'],r['sink']))
            if r['name']=='candidate':
                require(r['spill_loads_B']==r['spill_stores_B']==c['LDL']==c['STL']==0,'candidate spill regression')
    require(len(pairs)==4,'missing A/B sinks')

def main():
    producers()
    rng=np.random.default_rng(780)
    results=[]
    for k in K_VALUES:
        base,num_old=schedule(k,4,20)
        for pl in range(35):
            order,num_new=schedule(k,3,pl)
            require(order==base,'changed tile stream')
        checks=matrix(rng,k,order)
        results.append(dict(K=k,original_pair_vectors=num_old,candidate_pair_vectors=num_new,
                            checkpoints=checks,positions=35))
    try:
        schedule(8192,3,14,True)
    except AssertionError as e:
        require(str(e)=='source fragment','unexpected negative control')
    else:
        raise AssertionError('negative control missed')
    if len(sys.argv)>1:
        validate(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))['rows'])
    print(json.dumps(results,indent=2))
    print('PASS including intentionally duplicated prefetch control')

if __name__=='__main__':
    main()
