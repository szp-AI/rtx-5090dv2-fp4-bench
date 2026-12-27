"""Fresh K, paired 4:8 FP4 GEMMs. Exact CPU reference and independent nibble decoding."""
from pathlib import Path
import hashlib,sys,os,time,json,ctypes as C
for k in ['MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='2'
import numpy as np
root=Path(__file__).resolve().parent
def check(value,label):
    if not value:raise ValueError(label)
def sha(x):return hashlib.sha256(x).hexdigest()
def configure():
    if os.name=='nt':
        k=C.WinDLL('kernel32')
        k.GetCurrentProcess.restype=C.c_void_p
        check(k.SetPriorityClass(C.c_void_p(k.GetCurrentProcess()),0x4000)==1,'priority')
PAIRS=[(0,1),(0,2),(0,3),(1,2),(1,3),(2,3)]
MASK=np.repeat([[k in p for k in range(4)] for p in PAIRS],2,axis=1).astype('u1')
CODE=np.array([1,2,9,10],dtype='u1')
SIGNED=np.array([1,2,-1,-2],dtype='i1')
DECODE=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],dtype='i1')
SCALES={0x30:.5,0x38:1.,0x40:2.}
CASES={'smoke':(512,768,1024),'balanced':(4352,5120,32768),
       'longk':(4352,5120,131072),'square':(8192,8192,32768),
       'compact':(4352,5120,65536)}
SEEDS=[12671331,17829457,64082117,25147063]
def decode(pack,sparse):
    x=np.empty((len(pack),pack.shape[1]*2),dtype='i1')
    x[:,0::2]=DECODE[pack&15]
    x[:,1::2]=DECODE[pack>>4]
    if sparse:
        mask=(x!=0).reshape(len(pack),-1,4,2)
        check((mask[...,0]==mask[...,1]).all() and (mask[...,0].sum(2)==2).all(),'paired 4:8')
    else:check((x!=0).all(),'dense')
    return x
def operand(seed,rows,k,sparse):
    rng=np.random.default_rng([seed,rows,k,int(sparse)])
    buf=np.empty((rows,k//2),dtype='u1')
    count=np.zeros(6,dtype='<i8')
    chunk=min(128,2097152//k)
    for first in range(0,rows,chunk):
        n=min(rows-first,chunk)
        bits=rng.integers(0,4,(n,k),dtype='u1')
        q=CODE[bits];w=SIGNED[bits]
        if sparse:
            pair=rng.integers(0,6,(n,k//8),dtype='u1')
            count+=np.bincount(pair.ravel(),minlength=6)
            keep=MASK[pair].reshape(n,k)
            q*=keep
            w= np.where(keep,w,0).astype('i1')
        block=buf[first:first+n]
        block[:]=(q[:,1::2]<<4)|q[:,0::2]
        check(np.array_equal(decode(block,sparse),w),'wire')
    if sparse:check(min(count)>0 and sum(map(int,count))==rows*k//8,'sparse coverage')
    return buf,count.tolist()
def cpu(a,b,factor):
    # Each signed operand represents a half-unit. Intermediate integer partial
    # sums have magnitude at most 2*K < 2^24 for all these cases.
    m,n,k=len(a),len(b),a.shape[1]*2
    check(2*k<2**24 and k%128==0 and m%128==0 and n%128==0,'geometry')
    out=np.empty((m,n),dtype='<f4')
    rhs=np.empty((n,k),dtype='<f4')
    for start in range(0,n,128):rhs[start:start+128]=decode(b[start:start+128],False)
    for start in range(0,m,256):
        block=decode(a[start:start+256],True).astype('<f4')
        np.matmul(block,rhs.T,out=out[start:start+256])
    del rhs
    check(np.isfinite(out).all() and np.abs(out).max()<=2*k,'range')
    out*=np.float32(factor*.25)
    # A second exact calculation uses int64 products on disjoint selected rows
    # and columns with a distinct unpacker, without relying on BLAS reductions.
    i=np.unique(np.linspace(0,m-1,23,dtype=int));j=np.unique(np.linspace(0,n-1,29,dtype=int))
    def expand(x):
        hi,lo=np.divmod(x,16)
        codes=np.stack([lo,hi],axis=-1).reshape(len(x),k)
        check(np.isin(codes,[0,1,2,9,10]).all(),'unexpected code')
        return np.where(codes>=8,8-codes.astype('<i8'),codes)
    exact=(expand(a[i])@expand(b[j]).T).astype('<f4')*(factor*.25)
    check(out[np.ix_(i,j)].tobytes()==exact.astype('<f4').tobytes(),'int64 sample')
    return out
def generate(kind,index):
    m,n,k=CASES[kind]
    seed=SEEDS[index]
    scalea,scaleb=[(0x38,0x38),(0x30,0x38),(0x38,0x40),(0x38,0x30)][index]
    start=time.monotonic()
    a,count=operand(seed,m,k,True);b,_=operand(seed,n,k,False)
    # Uniform scales, including padding. Reserve a byte per 16 logical
    # elements on BOTH sides, also sufficient for a byte per group of 32.
    sa=np.full(m*k//16,scalea,'u1');sb=np.full(n*k//16,scaleb,'u1')
    ref=cpu(a,b,SCALES[scalea]*SCALES[scaleb])
    check(a.nbytes==m*k//2 and b.nbytes==n*k//2 and ref.nbytes==m*n*4,'sizes')
    host=(a,b,sa,sb,ref)
    for p in host:p.flags.writeable=False
    meta=dict(kind=kind,seed=seed,m=m,n=n,k=k,scale=[scalea,scaleb],mask_counts=count,
        ops=2*m*n*k,nonzero_ops=m*n*k,words=m*n,sha256=[sha(p) for p in host],
        lengths=[p.nbytes for p in host],zero_words=int((ref==0).sum()),int64_checks=23*29)
    print('CPU FP4',kind,index,meta['sha256'][-1][:16],round(time.monotonic()-start,2),'sec',flush=True)
    return host,meta
if __name__=='__main__':
    configure()
    for k in (sys.argv[1:] or ['smoke']):generate(k,0)
