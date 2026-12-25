"""Host-only E2M1 mathematical witness. K64 E2M1 uses bits 2..5. K128 remains packed x8."""
import os,hashlib,json,sys
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import numpy as np
from pathlib import Path
def need(x,why):
    if not x:raise ValueError(why)
def sha(a):return hashlib.sha256(memoryview(np.ascontiguousarray(a))).hexdigest()
pairs=((0,1),(0,2),(0,3),(1,2),(1,3),(2,3))
values=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],np.int32)
def pack(x,bits):
    need(bits in (4,8) and x.shape[-1]==32//bits and x.dtype.kind in "ui" and
         x.size>0 and x.min()>=0 and x.max()<=15,'unpacked E2M1 codes')
    if bits==8:
        # Only K64, before upload. Never shift the packed K128 operand.
        x=(x.astype("<u4") & 15)<<2
    n=32//bits
    return (x.astype('<u4')<<(np.arange(n,dtype='<u4')*bits)).sum(-1,dtype='<u4')
def encode(a,b,bits):
    # OMMA K128 packs nibbles. QMMA K64 uses zero-padded E2M1 bytes.
    n=len(a);w=32//bits
    left=pack(a.reshape(n,8,2,8,2,4,w).transpose(0,1,3,5,4,2,6),bits)
    right=pack(b.reshape(n,8,8,4,4,w).transpose(0,1,2,4,3,5),bits)
    return np.concatenate([left.reshape(n,8,32,4),right.reshape(n,8,32,4)],axis=1)
def decode(tile,meta,bits):
    n=len(tile);w=32//bits
    z=(tile[...,None]>>(np.arange(w,dtype='<u4')*bits))&((1<<bits)-1)
    need(bits in (4,8),'bit width')
    if bits==8:
        need(not (z&0xc3).any(),'K64 pad')
        z=(z>>2)&15
    need(z.max()<16,'candidate pad')
    a=values[z[:,:8].reshape(n,8,8,4,2,2,w).transpose(0,1,5,2,4,3,6)]
    b=values[z[:,8:].reshape(n,8,8,4,4,w).swapaxes(3,4)].reshape(n,64,-1)
    idx=np.stack((meta&3,(meta>>2)&3),axis=-1).astype('intp')
    stride=2 if bits==4 else 1
    full=np.zeros((n,8,16,16,4,stride),dtype='i4')
    np.put_along_axis(full,idx[:,:,None,None,:,None],a.reshape(n,8,16,16,2,stride),axis=-2)
    return full.reshape(n,128,-1),b
def witness(seed,n):
    need(n in (1,16384,32768),'count')
    rng=np.random.default_rng(seed)
    z=510;panels=np.empty((z,3,16,32,4),'<u4');desc=np.empty((z,9),'<u4')
    want=np.empty((z,128,64),'<f4')
    mapping=np.arange(128).reshape(16,8)[:,[0,2,4,6,1,3,5,7]].ravel()
    masks=np.array([(x+4*y)*0x11111111 for x,y in pairs],'<u4')
    for start in range(0,z,10):
        sl=slice(start,start+10)
        # Half units. Each original eight has two of its four complete pairs.
        a=rng.choice(np.array([1,9],'u1'),(10,128,64))
        b=rng.choice(np.array([1,2,9,10],'u1'),(10,64,128))
        k=rng.integers(0,6,(10,8))
        desc[sl,:8]=masks[k];desc[sl,8]=0x7e7e7e7e
        ax=np.zeros((10,8,16,16,4,2),'i4')
        for j,pr in enumerate(pairs):
            for side,which in enumerate(pr):
                np.copyto(ax[...,which,:],values[a].reshape(10,8,16,16,2,2)[...,side,:],where=(k==j)[...,None,None,None])
        ax=ax.reshape(10,128,128)
        need(np.all((ax[:,:,mapping].reshape(10,128,32,4)!=0).sum(3)==2),'2:4')
        # Reference in signed half units, with shared 0.5 x 0.5 panel scales.
        gold=(ax.astype('f8')@values[b].astype('f8').swapaxes(1,2)).astype('i4')
        panels[sl,0]=encode(a,b,4)
        au=a.reshape(10,128,16,2,2).swapaxes(-1,-2).reshape(10,128,64)
        bu=b[:,:,mapping]
        for part in range(2):
            panels[sl,part+1]=encode(au[:,:,part*32:part*32+32],bu[:,:,part*64:part*64+64],8)
        terms=[]
        for plane in range(3):
            rr,cc=decode(panels[sl,plane],desc[sl,:8],4 if plane==0 else 8)
            idx=np.arange(128) if plane==0 else mapping[(plane-1)*64:plane*64]
            need(np.array_equal(rr,ax[:,:,idx]) and np.array_equal(cc,values[b][:,:,idx]),'plane and K order')
            terms.append((rr.astype('f8')@cc.astype('f8').swapaxes(1,2)).astype('i4'))
        need(np.array_equal(terms[0],gold) and np.array_equal(terms[1]+terms[2],gold),'partial dots')
        got=terms[0].copy();owners=np.zeros((128,64),np.int8)
        for w in range(4):
            for j in range(16):
                i0=16*((w//2)*4+j//4);j0=8*((w%2)*4+j%4)
                ix=np.s_[:,i0:i0+16,j0:j0+8];owners[ix[1:]]+=1
                if j in (0,1,2,5,6):got[ix]=terms[1][ix]+terms[2][ix]
        need((owners==1).all() and np.array_equal(got,gold),'unique owner')
        need(64*2*2*n<2**24,'exact scaled sum')
        want[sl]=(gold*(2*n/16.)).astype('<f4')
    return (panels,desc),want
if __name__=='__main__':
    report=[]
    for n,seed in ((1,340611),(16384,340612),(32768,340613)):
        (panels,desc),gold=witness(seed,n)
        report.append(dict(seed=seed,n=n,panel_sha256=sha(panels),desc_sha256=sha(desc),gold_sha256=sha(gold),
                           words=gold.size,device=False,abi='K64 E2M1 bits 2..5, ordered pair indices shared'))
    print(json.dumps(report,indent=2))

