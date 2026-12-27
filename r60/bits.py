"""Independent signed bit-plane oracle for ordered sparse E2M1 panels.
Works on packed words, without GEMM, BLAS, Tensor cores or GPU libraries.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import numpy as np
from hashlib import sha256
def need(v,t):
    if not v:raise ValueError(t)
def sha(x):return sha256(memoryview(np.ascontiguousarray(x)).cast('B')).hexdigest()
def decode(raw,desc):
    count=len(raw)
    need(raw.dtype=='<u4' and raw.shape==(count,3,16,32,4) and desc.shape==(count,9) and desc.dtype=='<u4','input')
    pair=desc[:,:8]&15
    need(((pair&3)<(pair>>2)).all() and (desc[:,:8]==pair*0x11111111).all(),'ordered metadata')
    need(np.isin(desc[:,8],[0x7e7e7e7e,0x7f7f7f7f]).all(),'scale')
    r,k=np.ogrid[:128,:64]
    a=(raw[:,0,r//16,4*(r%8)+k//8%4,2*(k//32)+(r//8)%2]>>(4*(k%8)))&15
    col,j=np.ogrid[:64,:128]
    b=(raw[:,0,8+col//8,4*(col%8)+j//8%4,j//32]>>(4*(j%8)))&15
    pos=(pair[...,None]>>(2*((k//2)%2)))&3
    index=8*(k//4)+2*pos+k%2
    need(np.all(index[:,:,1:]>index[:,:,:-1]),'selected pair order')
    selected=np.take_along_axis(b[:,None,:,:],index[:,:,None,:].astype(np.intp),axis=3)
    return a.reshape(count,8,16,64).astype('u1'),selected.astype('u1')
def fields(x):
    # E2M1 in units of one half. Encoding 8 is a signed zero.
    exp=(x>>1)&3
    mag=np.where(exp==0,x&1,(2+(x&1))<<np.maximum(0,exp.astype('i2')-1)).astype('u1')
    def word(mask):
        return np.packbits(mask,axis=-1,bitorder='little').view('<u8')[...,0]
    sign=word(x>=8)
    values=[(j,word(((mag>>j)&1)!=0)) for j in range(4) if (mag&(1<<j)).any()]
    return values,sign,int(mag.max())
def one(raw,desc,n):
    need(n in (1,8192,32768),'rounds')
    a,b=decode(raw,desc)
    left,ls,la=fields(a);right,rs,lb=fields(b)
    need(la*lb*64*(2*n)<2**24,'exact scaled sum')
    neg=ls[...,None]^rs[:,:,None,:]
    dot=np.zeros_like(neg,dtype='i4')
    for i,x in left:
        for j,y in right:
            both=x[...,None]&y[:,:,None,:]
            dot+=(np.bitwise_count(both).astype('i4')-2*np.bitwise_count(both&neg).astype('i4'))<<(i+j)
    factor=np.where(desc[:,8]==0x7e7e7e7e,n/8,n/2).astype('<f4')
    return dot.reshape(len(raw),128,64).astype('<f4')*factor[:,None,None]
def check(data,chunk=30):
    (packed,meta),gold,n=data
    need(gold.dtype=='<f4' and gold.shape==(len(meta),128,64) and gold.flags.c_contiguous,'output shape')
    bad=0
    for i in range(0,len(meta),chunk):
        sl=slice(i,i+chunk)
        z=one(packed[sl],meta[sl],n)
        bad+=int(np.count_nonzero(z.view('<u4')!=gold[sl].view('<u4')))
    need(bad==0,'oracle mismatch '+str(bad))
    return dict(input_sha256=[sha(packed),sha(meta)],output_sha256=sha(gold),words=int(gold.size),rounds=n,errors=bad)
def places(w,order,count=2040):
    need(count in (510,2040),'tile count')
    need(w in (4,8,16) and sorted(order)==list('0123'),'layout')
    blocks=16//w
    owners=np.zeros((128,64),'u1')
    for bx in range(blocks):
        for tid in range(32*w):
            wi=bx*w+tid//32
            for j in map(int,order):
                for h in range(4):
                    r=16*(2*(wi//4)+j//2)+tid%32//4+8*(h//2)
                    c=8*(2*(wi%4)+j%2)+2*(tid%4)+h%2
                    need((r//16)*8+c//8==(wi//4)*16+8*(j//2)+2*(wi%4)+j%2,'operand')
                    owners[r,c]+=1
    need(np.all(owners==1),'collision or hole')
    tiles=np.arange(count*blocks)//blocks
    need((np.bincount(tiles)==blocks).all() and tiles[-1]==count-1,'tiles')
    return dict(warps=w,order=order,blocks=count*blocks,words=count*8192,copies_per_word=1)
