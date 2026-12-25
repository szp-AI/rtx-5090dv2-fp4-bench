"""Deterministic CPU references for R32. No supplied pool work or credential is ever used."""
import os
for x in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[x]='1'
import numpy as np
import hashlib
from k780_issue import check

SEEDS=(32177239,32177384,32177527,32177702)
K=65536
def sha(x):return hashlib.sha256(memoryview(np.ascontiguousarray(x))).hexdigest()


def dense(a,b,pairs):
    # Each 128-wide integer dot product is exact in binary64.
    sums=np.zeros((160,256),'<u4')
    fold=np.zeros((16,256),'<u4')
    a=a.astype('f8');b=b.astype('f8')
    for i,part in enumerate(pairs.reshape(-1,128,2,2)):
        l=64+a[:,part[:,0,0]]-a[:,part[:,0,1]]
        h=64+b[:,part[:,1,0]]-b[:,part[:,1,1]]
        sums+=(l@h.T).astype('<u4')
        w=sums.reshape(2,5,2,8,4,8,4,2).transpose(0,4,3,6,1,2,5,7).reshape(256,160)
        prev=fold[i%16]
        fold[i%16]=((prev<<13)|(prev>>19))^np.bitwise_xor.reduce(w,axis=1)
    return sums,fold


def integer(seed,mixed,lo,waves=1):
    # Permute whole lane groups. Check the permutation against fresh dense tiles.
    rng=np.random.default_rng(seed)
    check(waves in (1,4,8,16) and (mixed or waves==1),'wave grid')
    rows,cols=(17*waves,10) if mixed else (204,128)
    count=rows*cols if mixed else 2720
    check(0<=lo<=rows*cols-count,'range')
    a=rng.integers(-32,32,(160,128),dtype='i1')
    b=rng.integers(-32,32,(256,128),dtype='i1')
    p=rng.integers(0,128,(K,2,2),dtype='<u4')
    eq=p[:,:,1]==p[:,:,0]
    p[:,:,1][eq]=(p[:,:,1][eq]+8)%128
    # Use the same 128-wide grouping as the existing K780 benchmark.
    from k780_device import reorder
    p=reorder(p)
    ix=((p[:,:,0]|(p[:,:,1]<<16))<<4).copy()
    out,history=dense(a,b,p)
    def random_order(length,h,w):
        seen=set()
        seq=[]
        while len(seq)<length:
            x,y=rng.permutation(h),rng.permutation(w)
            pair=tuple(x)+tuple(y)
            if pair not in seen:seq.append((x,y));seen.add(pair)
        return seq
    row=random_order(rows,2,8);col=random_order(cols,4,4)
    rr=np.array([np.arange(160).reshape(2,5,2,8)[x][:,:,:,y].ravel() for x,y in row])
    cc=np.array([np.arange(256).reshape(4,8,4,2)[x][:,:,y,:].ravel() for x,y in col])
    a1=a[rr].reshape(-1,128)
    if not mixed:a1=np.concatenate([a1,rng.integers(-32,32,(128,128),dtype='i1')])
    b1=b[cc].reshape(-1,128)
    def packed(q):return (q.astype('i2')+32).astype('u1').reshape(-1,16,128).transpose(0,2,1).copy()
    planes=(packed(a1),packed(b1),ix,np.zeros(16,'<u4'))
    gold=np.full((lo+count,16,256),0xa5a5a5a5,'<u4')
    if mixed:matrix=np.empty((count,160,256),'<u4')
    logical=history.reshape(16,2,4,8,4)
    for block in range(lo,lo+count):
        i,j=divmod(block,cols)
        x,y=row[i];u,v=col[j]
        gold[block]=logical[:,x][:,:,u][:,:,:,y][:,:,:,:,v].reshape(16,256)
        if mixed:matrix[block]=out[rr[i]][:,cc[j]]
    for block in (lo,lo+cols-1,lo+count-1):
        i,j=divmod(block,cols)
        ref,fold=dense(a1[160*i:160*(i+1)],b1[256*j:256*(j+1)],p)
        check(np.array_equal(gold[block],fold) and (not mixed or np.array_equal(matrix[block],ref)),'CPU tile')
    check(len({sha(x) for x in gold[lo:]})==count,'distinct histories')
    return planes,([matrix,gold] if mixed else [gold]),dict(
        seed=seed,grid=[cols,rows] if mixed else [170,1],m=len(a1),n=len(b1),k=K,
        lo=lo,hi=lo+count,ops=2*160*256*count*K,imma=count*8* (28 if mixed else 40)*(K//32))


def sparse(seed,steps=1024):
    # Packed 2:4 E2M1, exact signed reference in sixteenths. The scale product differs by panel.
    rng=np.random.default_rng(seed)
    codes=np.array([1,2,3,4,9,10,11,12],np.uint8)
    vals=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],np.int32)
    pairs=[(0,1),(0,2),(0,3),(1,2),(1,3),(2,3)]
    masks=np.array([(x+4*y)*0x11111111 for x,y in pairs],'<u4')
    def pack(x):return (x.astype('<u4')<<(np.arange(8,dtype='<u4')*4)).sum(axis=-1,dtype='<u4')
    check(steps in (512,768,1024),'dual rounds')
    z=1020
    inp=np.empty((z,2,16,32,4),'<u4');desc=np.empty((z,2,10),'<u4');gold=np.empty((z,128,64),'<f4')
    for start in range(0,z,20):
        a=rng.choice(codes,size=(20,2,128,64))
        b=rng.choice(codes,size=(20,2,64,128))
        mask=rng.integers(0,6,(20,2,8))
        s=slice(start,start+20)
        inp[s,:,:8]=pack(a.reshape(20,2,8,2,8,2,4,8).transpose(0,1,2,4,6,5,3,7)).reshape(20,2,8,32,4)
        inp[s,:,8:]=pack(b.reshape(20,2,8,8,4,4,8).transpose(0,1,2,3,5,4,6)).reshape(20,2,8,32,4)
        desc[s,:,:8]=masks[mask]
        desc[s,:,8:]=0x30303030
        desc[s,0,8+(seed%2)]=0x38383838
        expanded=np.zeros((20,2,8,16,16,4,2),np.int32)
        aq=vals[a].reshape(20,2,8,16,16,2,2)
        for q,pair in enumerate(pairs):
            for j,loc in enumerate(pair):
                np.copyto(expanded[...,loc,:],aq[...,j,:],where=(mask==q)[...,None,None,None])
        expanded=expanded.reshape(20,2,128,128)
        check(np.all(np.count_nonzero(expanded,axis=-1)==64),'sparsity')
        ref=expanded.astype('f8')@vals[b].astype('f8').swapaxes(-1,-2)
        exact=(2*ref[:,0]+ref[:,1])*steps
        check(np.max(np.abs(exact))<2**24,'exact output')
        gold[s]=(exact/16).astype('<f4')
    check(len({sha(x) for x in gold})==z and len(set(desc[:,:,:8].ravel()))==6,'FP4 diversity')
    return (inp,desc),[gold],dict(seed=seed,grid=[z,1],rounds=steps,ops=z*2*128*64*128*2*steps,omma=z*4*32*steps)


def make(kind,j):
    seed=SEEDS[j]+{'k':0,'mix':100000,'fp':200000}[kind]
    if kind=='fp':x,y,m=sparse(seed)
    else:x,y,m=integer(seed,kind=='mix',2720*(j%2) if kind=='k' else 0)
    m['inputs']=[sha(u) for u in x]
    m['outputs']=[(u.nbytes,sha(u)) for u in y]
    m['kind']=kind
    return x,m


if __name__=='__main__':
    for kind in ('k','mix','fp'):
        for j in range(len(SEEDS)):
            _,m=make(kind,j)
            print(kind,j,m['ops'],m['outputs'][0][1][:12],flush=True)
