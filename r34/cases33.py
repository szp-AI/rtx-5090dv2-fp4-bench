"""Fresh CPU-only panels for NVRTC33. No module imports the device driver."""
import os,hashlib,math
for key in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS']:os.environ[key]='1'
import numpy as np
def need(b,tag):
    if not b:raise ValueError(tag)
def sha(a):return hashlib.sha256(memoryview(np.ascontiguousarray(a))).hexdigest()
def finish(arr,gold,kind,grid,n):
    need(all(v.flags.c_contiguous for v in arr),'linear ABI')
    return arr,dict(kind=kind,rounds=n,grid=[grid,1],inputs=list(map(sha,arr)),outputs=[(gold.nbytes,sha(gold))])
def integer(seed,n,verify=False):
    """Each of 1360 independent warps owns 32 x 40 results. No modulo overflow."""
    need(n in (16384,32768),'n')
    rng=np.random.default_rng(seed)
    a,b=(rng.integers(0,32,(1360,d,32),dtype='u1') for d in (32,40))
    need(n*31*31*32<2**31,'overflow')
    ref=(a.astype('i4')@b.astype('i4').swapaxes(1,2))*n
    if verify:
        # Locate every C lane in every one of the ten m16n8 fragments. Independently
        # unpack the four-byte DP operands and recover all 32 signed-safe sums.
        words=lambda u:u.view('<u4').reshape(1360,-1,8)
        g,t=np.arange(32)//4,np.arange(32)%4
        out=np.zeros_like(ref);owners=np.zeros((32,40),'i4')
        for z in range(10):
            for h in range(4):
                r=16*(z//5)+g+8*(h//2);c=8*(z%5)+2*t+h%2
                av,bv=words(a)[:,r],words(b)[:,c]
                got=sum((((av>>s)&255)*((bv>>s)&255)).sum(axis=-1,dtype='<u4') for s in (0,8,16,24))
                out[:,r,c]=got*n
                np.add.at(owners,(r,c),1)
        need((owners==1).all() and sha(out)==sha(ref),'integer lane check')
        # Lanes g*4+t issue A[row=g(+8), k4=t(+4)] and B[col=g, k4=t(+4)].
        def fragments(w,rows):
            f=w.reshape(1360,-1,rows,8)
            v=np.stack([f[:,:,g+8*h,t+4*k] for k in range(2) for h in range(rows//8)],axis=-1)
            return v.reshape(1360,-1,8,4,2,rows//8).transpose(0,1,5,2,4,3).copy().reshape(w.shape)
        for data,rows in ((a,16),(b,8)):
            need(sha(fragments(words(data),rows))==sha(data),'mma lane check')
    return finish([a,b],ref,'het',170,n)

PAIRS=((0,1),(0,2),(0,3),(1,2),(1,3),(2,3))
def sparse(seed,n,tag,verify=False):
    """Keep dense logical A,B and scale products identical across the five arms."""
    need(n in (16384,32768) and tag in ('f4','f8','f2','f82','f42'),'FP case')
    # Values in half units. Worst absolute sum, in sixteenths, <= 12,582,912.
    need(64*1*2*(2+1)*n<2**24,'exact fp32')
    rng=np.random.default_rng(seed)
    codes=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],dtype='i4')
    maskwords=np.array([(x+4*y)*0x11111111 for x,y in PAIRS],'<u4')
    def pack(v):return (v.astype('<u4')<<(4*np.arange(8,dtype='<u4'))).sum(-1,dtype='<u4')
    z=510
    tile=np.empty((z,2,16,32,4),'<u4')
    desc=np.empty((z,2,10),'<u4')
    out=np.empty((z,128,64),'<f4')
    one,half=(0x38383838,0x30303030) if tag=='f4' else (0x7f7f7f7f,0x7e7e7e7e)
    for i in range(0,z,10):
        sl=slice(i,i+10);a=rng.choice(np.array([1,9],'u1'),(10,2,128,64))
        b=rng.choice(np.array([1,2,9,10],'u1'),(10,2,64,128))
        k=rng.integers(0,6,(10,2,8))
        desc[sl,:,:8]=maskwords[k]
        desc[sl,:,8:]=half;desc[sl,0,8+(seed&1)]=one
        tile[sl,:,:8]=pack(a.reshape(10,2,8,2,8,2,4,8).transpose(0,1,2,4,6,5,3,7)).reshape(10,2,8,32,4)
        tile[sl,:,8:]=pack(b.reshape(10,2,8,8,4,4,8).transpose(0,1,2,3,5,4,6)).reshape(10,2,8,32,4)
        if tag=='f42':
            desc[sl,0,8:]=0x30303030
            desc[sl,0,8+(seed&1)]=0x38383838
        # Dense definition uses 2 nonzero PAIRS among 4 pairs in every 8 entries.
        dense=np.zeros((10,2,8,16,16,4,2),'i4')
        ca=codes[a].reshape(10,2,8,16,16,2,2)
        for j,pair in enumerate(PAIRS):
            for h,l in enumerate(pair):
                np.copyto(dense[...,l,:],ca[...,h,:],where=(k==j)[...,None,None,None])
        dense=dense.reshape(10,2,128,128)
        need(np.all(np.count_nonzero(dense,axis=-1)==64),'sparse rows')
        dot=dense.astype('f8')@codes[b].astype('f8').swapaxes(-2,-1)
        out[sl]=(dot[:,0]*2+dot[:,1])*(n/16.)
        if verify:
            # Reconstruct dense A from packed lanes and metadata words only.
            decomp=(tile[sl,...,None]>>(4*np.arange(8,dtype='<u4')))&15
            a2=codes[decomp[:,:,:8].reshape(10,2,8,8,4,2,2,8).transpose(0,1,2,6,3,5,4,7)].reshape(10,2,8,16,16,2,2)
            b2=codes[decomp[:,:,8:].reshape(10,2,8,8,4,4,8).swapaxes(4,5)].reshape(10,2,64,128)
            idx=desc[sl,:,:8];pos=np.stack((idx&3,(idx>>2)&3),axis=-1)
            rec=np.zeros((10,2,8,16,16,4,2),'i4')
            np.put_along_axis(rec,pos[...,None,None,:,None].astype('intp'),a2,axis=-2)
            rec=rec.reshape(10,2,128,128)
            need(sha(dense)==sha(rec) and sha(codes[b])==sha(b2),'sparse operands')
            sc=desc[sl,:,8:]
            need(np.all(sc==(sc&255)*0x01010101),'scale lane')
            scale=(sc&255).astype('i4')
            exp=(scale-56)//8 if tag=='f4' else scale-127
            if tag=='f42':exp[:,0]=(scale[:,0]-56)//8
            sb=2.**exp.sum(-1)
            r=(rec.astype('f8')@b2.astype('f8').swapaxes(-1,-2))*sb[...,None,None]
            check=(r.sum(1)*(n/4.)).astype('<f4')
            need(sha(check)==sha(out[sl]),'sparse full output')
    need(len(np.unique(desc[:,:,:8]))==6 and len(set(map(sha,out)))==len(out),'FP diversity')
    return finish([tile,desc],out,'fp',510,n)

