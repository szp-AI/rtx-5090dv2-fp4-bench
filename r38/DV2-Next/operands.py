"""Numerical fixtures. This module is independent of the CUDA driver.
Data only contain random numbers. Multiplication by 2 in counts denotes one multiply plus one add.
"""
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import numpy as np
from prepare import M,N,R,check,digest
def packed(x):
    # 8 E2M1 values per uint32, little nibble first.
    return (x.astype('<u4') << (np.arange(8,dtype='<u4')*4)).sum(axis=-1,dtype='<u4')
def strips(x):
    z,h,r=x.shape
    return np.ascontiguousarray(x.reshape(z,h//16,16,r).transpose(0,1,3,2))
def basis(seed,z,k,edge=False):
    check(1<=z<=170 and k%128==0 and 128<=k<=65536,'basis problem')
    rng=np.random.default_rng(seed)
    a=rng.integers(0,64,(z,M,R),dtype=np.uint8)
    b=rng.integers(0,64,(z,N,R),dtype=np.uint8)
    ix=rng.integers(0,128,(z,k,4),dtype=np.uint8)
    if edge:
        for x in (a,b):
            x[:,0::3,0]=0
            x[:,0::3,127]=63
        ix[:,0::5]=[0,127,0,127]
        ix[:,1::5]=[127,0,127,0]
        ix[:,2::5]=[63,63,16,16]
        ix[:,-1]=[0,127,127,0]
    return a,b,ix
def matrix_ref(a,b,ix):
    # Independent CPU check for the synthetic linear stage, including all 65,536 K terms.
    # Use a histogram of the original indices to avoid a large MxK allocation.
    # Every input term and intermediate sum remains within exact integer range of f64.
    check(0<len(ix)<=65536 and ix.max()<128 and a.max()<64 and b.max()<64,'operands')
    p,q,r,s=ix.astype(np.int32).T
    def counts(u,v):
        return np.bincount(u*R+v,minlength=R*R).reshape(R,R)
    d=np.empty((R+1,R+1),np.int64)
    d[:R,:R]=counts(p,r)-counts(q,r)-counts(p,s)+counts(q,s)
    d[:R,R]=64*(np.bincount(p,minlength=R)-np.bincount(q,minlength=R))
    d[R,:R]=64*(np.bincount(r,minlength=R)-np.bincount(s,minlength=R))
    d[R,R]=4096*len(ix)
    x=np.ones((M,R+1),np.float64)
    y=np.ones((N,R+1),np.float64)
    x[:,:R],y[:,:R]=a,b
    out=(x@d.astype(np.float64))@y.T
    check(np.all((out>=len(ix)) & (out<=127**2*len(ix)) & (out==np.rint(out))),'bound')
    return out.astype('<i4')
def int_fixture(seed,z,k,edge=False):
    a,b,i=basis(seed,z,k,edge)
    return [strips(a),strips(b),i], [digest(matrix_ref(x,y,t).tobytes()) for x,y,t in zip(a,b,i)]
# Exact signed E2M1 in units of 1/2. Keep all four selected elements in every group nonzero.
CODES=np.array([1,2,3,4,9,10,11,12],np.uint8)
X2=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],np.int32)
PAIRS=[(0,1),(0,2),(0,3),(1,2),(1,3),(2,3)]
def sparse(seed,n):
    check(0<n<=1020,'CTA count')
    rng=np.random.default_rng(seed)
    a=rng.choice(CODES,size=(n,2,128,64))
    b=rng.choice(CODES,size=(n,2,64,128))
    mask=(np.arange(n*2*8).reshape(n,2,8)+seed)%6
    # Use two swapped placements of FP4 scale factors. Both placements
    # are binary-exact. A and B both scaled by 1/2 in the second panel.
    # Selected scale products are 1/2 and 1/4.
    scales=np.array([[0x30303030,0x38383838],[0x30303030,0x30303030]],'<u4')
    if seed%2:scales=scales[:,::-1]
    return a,b,mask,scales
def encode_fp(data):
    a,b,mask,scales=data
    n=len(a)
    t=np.empty((n,2,16,32,4),'<u4')
    # A[hK][hM] and B[quarterK] as described for sparse m16n8k128.
    t[:,:,:8]=packed(a.reshape(n,2,8,2,8,2,4,8).transpose(0,1,2,4,6,5,3,7)).reshape(n,2,8,32,4)
    t[:,:,8:]=packed(b.reshape(n,2,8,8,4,4,8).transpose(0,1,2,3,5,4,6)).reshape(n,2,8,32,4)
    desc=np.empty((n,2,10),'<u4')
    m=np.array([(x+4*y)*0x11111111 for x,y in PAIRS],'<u4')
    desc[:,:,:8]=m[mask]
    desc[:,:,8:]=scales
    return t,desc
def fp_ref(data,rounds):
    # Direct full 128x64 by panel expansion, using int32 in units of 1/16.
    # At most 2*64*4*4*4*1024 units including both panels, below 2^24.
    check(1<=rounds<=1024,'rounds')
    a,b,mask,scales=data
    n=len(a)
    logical=np.zeros((n,2,8,16,16,4,2),np.int32)
    aq=X2[a].reshape(n,2,8,16,16,2,2)
    for q,where in enumerate(PAIRS):
        for i,loc in enumerate(where):
            np.copyto(logical[...,loc,:],aq[...,i,:],where=(mask==q)[...,None,None,None])
    vals=logical.reshape(n,2,128,128)
    check(np.all(np.count_nonzero(vals,axis=-1)==64),'sparse')
    z=vals@X2[b].swapaxes(-1,-2)
    scale={0x30303030:1,0x38383838:2}
    weights=[scale[int(sa)]*scale[int(sb)] for sa,sb in scales]
    correct=((z[:,0]*weights[0]+z[:,1]*weights[1])*rounds)
    check(np.max(np.abs(correct))<2**24,'exact fp32 outputs')
    return correct.astype('<f4')*np.float32(1/16)
def fp_fixture(seed,n,rounds):
    d=sparse(seed,n)
    return list(encode_fp(d)), [digest(q.tobytes()) for q in fp_ref(d,rounds)]

