"""Independent CPU-only reference for synthetic K780 blocks with fresh basis rows.
The K=128 partial dot products are exact in float32. Running sums use uint32.
No pool data and no GPU calls. The cache holds synthetic histories only.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import sys,time,os,hashlib,json
for v in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[v]='1'
root=Path(__file__).resolve().parent
sys.path[:0]=[str(root),str(root.parent/'g1')]
from full import check,d,inputs,np
TILES=2720
M=N=32768
K=65536
SEEDS=(7157083,8179425,3819463,5697269)
CACHE=root/'cpu_reference'
def source(seed):
    rng=np.random.default_rng(seed)
    a=rng.integers(-32,32,(M,128),dtype='i1')
    b=rng.integers(-32,32,(N,128),dtype='i1')
    p=rng.integers(0,128,(K,2,2),dtype='<u4')
    eq=p[:,:,1]==p[:,:,0]
    p[:,:,1][eq]=(p[:,:,1][eq]+8)%128
    p=d.reorder(p)
    return a,b,p
def packed(a,b,p):
    def strips(t):
        return (t.astype('i2')+32).astype('u1').reshape(-1,16,128).transpose(0,2,1).copy()
    return strips(a),strips(b),((p[:,:,0]|(p[:,:,1]<<16))<<4).copy(),np.zeros(16,'<u4')
def expanded(t,p):
    # Signed basis values are in [-32,31]. Expanded values lie in [1,127].
    rows=np.ascontiguousarray(t.T,'i2')
    n=len(t)
    a=np.empty((K//128,n,128),'u1')
    for k in range(0,K,1024):
        block=p[k:k+1024]
        x=64+rows[block[:,0]]-rows[block[:,1]]
        check(x.min()>=1 and x.max()<=127,'range')
        a[k//128:k//128+8]=x.reshape(8,128,n).transpose(0,2,1)
    return a
def stripe(a0,b,p,base_row,first_col,ncol):
    y=expanded(b[first_col*256:(first_col+ncol)*256],p[:,1,:])
    # 128*127^2 fits below 2^24. Each accumulation and product is integral.
    # At full K the nonnegative accumulator fits in int32 as well.
    check(128*127**2<2**24 and K*127**2<2**31,'exactness')
    rows=a0.shape[1]//160
    out=np.empty((rows,ncol,16,256),'<u4')
    for top in range(0,rows,3):
        size=min(3,rows-top)
        sums=np.zeros((size*160,ncol*256),'<u4')
        part=np.empty(sums.shape,'f4')
        fold=np.zeros((16,size,ncol,2,4,8,4),'<u4')
        # Preserve all 160 accumulators associated with a lane, then reduce each axis.
        for i in range(512):
            ax=a0[i,top*160:(top+size)*160].astype('f4')
            by=y[i].astype('f4')
            np.matmul(ax,by.T,out=part)
            np.add(sums,part.astype('<u4'),out=sums)
            s=sums.reshape(size,2,5,2,8,ncol,4,8,4,2)
            w=(s[...,0]^s[...,1])
            w=np.bitwise_xor.reduce(w,axis=7)
            w=np.bitwise_xor.reduce(w,axis=2)
            w=(w[:,:,0]^w[:,:,1]).transpose(0,3,1,4,2,5)
            prev=fold[i%16]
            prev[:]=((prev<<13)|(prev>>19))^w
        out[top:top+size]=fold.transpose(1,2,0,3,4,5,6).reshape(size,ncol,16,256)
    return first_col,out
def check_samples(a,b,p,lo,history,all_samples=True):
    for i in ([0,1,127,679,1371,2083,TILES-1] if all_samples else [0,TILES-1]):
        r,c=divmod(i+lo,128)
        _,gold=inputs.dense(a[r*160:r*160+160],b[c*256:c*256+256],p)
        check(np.array_equal(history[i],gold),'float64 cross-check '+str(i))
    check(history.shape==(TILES,16,256) and history.dtype==np.dtype('<u4'),'shape')
    q=history.transpose(0,2,1).copy().reshape(-1,16)
    check(len(np.unique(q[:,:2].copy().view('u8')))==TILES*256,'duplicate prefixes')
def one(index,quick=False):
    start=time.monotonic()
    seed=SEEDS[index]
    lo=index*TILES
    a,b,p=source(seed)
    first=lo//128
    stop=(lo+TILES+127)//128
    if quick:stop=first+3
    a0=expanded(a[first*160:stop*160],p[:,0,:])
    print('CPU',seed,first,stop,'rows prepared',round(time.monotonic()-start,2),flush=True)
    if quick:
        _,h=stripe(a0,b,p,first,0,4)
        for r,c in [(0,0),(1,3),(2,1)]:
            _,gold=inputs.dense(a[r*160:r*160+160],b[c*256:c*256+256],p)
            check(np.array_equal(h[r,c],gold),'cross-check')
        print('3/3 float64 cross-checks OK',round(time.monotonic()-start,2))
        return
    history=np.empty((stop-first,128,16,256),'<u4')
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs=[ex.submit(stripe,a0,b,p,first,c,4) for c in range(0,128,4)]
        for i,f in enumerate(as_completed(futs),1):
            c,data=f.result()
            history[:,c:c+4]=data
            if i%4==0:print('STRIPES',index,i,'/32',round(time.monotonic()-start,2),flush=True)
    h=history.reshape(-1,16,256)[lo%128:lo%128+TILES].copy()
    check_samples(a,b,p,lo,h)
    meta=dict(seed=seed,lo=lo,hi=lo+TILES,grid=[170,1],m=M,n=N,k=K,
        ops=2*160*256*TILES*K,imma=TILES*8*40*(K//32))
    md=dict(metadata=meta,histories=inputs.sha(h),planes=list(map(inputs.sha,packed(a,b,p))),
        float64_tiles=7,unique_prefixes=TILES*256,script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    CACHE.mkdir(exist_ok=True)
    with (CACHE/(str(seed)+'.npy')).open('xb') as f:np.save(f,h,allow_pickle=False)
    with (CACHE/(str(seed)+'.json')).open('x') as f:json.dump(md,f,indent=2)
    print('SAVED',seed,md['histories'],round(time.monotonic()-start,2),flush=True)
def load_cached(i):
    seed=SEEDS[i]
    md=json.loads((CACHE/(str(seed)+'.json')).read_bytes())
    h=np.load(CACHE/(str(seed)+'.npy'),allow_pickle=False)
    a,b,p=source(seed)
    check(md['script']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'reference source')
    ps=packed(a,b,p)
    check(inputs.sha(h)==md['histories'] and list(map(inputs.sha,ps))==md['planes'],'cached arrays')
    check_samples(a,b,p,i*TILES,h,False)
    return ps,h,md['metadata']
if __name__=='__main__':
    if len(sys.argv)==1:one(0,True)
    elif sys.argv[1]=='--compute':
        for i,s in enumerate(SEEDS):
            if (CACHE/(str(s)+'.json')).exists():load_cached(i)
            else:one(i)
    else:raise SystemExit('--compute to generate the four synthetic CPU references')
