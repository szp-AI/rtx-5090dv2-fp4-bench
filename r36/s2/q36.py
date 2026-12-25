"""Deterministic sparse input probes. No driver, no GPU fallback, no timed CLI."""
import os,hashlib,json
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[k]='1'
import numpy as np
if __package__:
    from . import reference36 as ref
    from .wire36 import describe, check_cross
else:
    import reference36 as ref
    from wire36 import describe, check_cross
U='<u4'
Q=('q0','q5','q16')
PRE=('q16','q0','q5')
N=32768
A=[0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12]
VAL=np.asarray(A,np.int32)
PAIRS=np.array([(0,1),(0,2),(0,3),(1,2),(1,3),(2,3)],int)
REORDER=np.array([j+8*i for i in range(16) for j in (0,2,4,6,1,3,5,7)])
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(v):
    return hashlib.sha256(memoryview(np.ascontiguousarray(v)).cast('B')).hexdigest()
def totals(t,n):
    need(t in Q and n in (1,N),'length or arm')
    num=int(t[1:]);steps=510*4*2*n
    o=steps*(16-num);q=steps*(2*num)
    ops=o*32768+q*16384
    need(ops==510*128*64*2*128*(2*n),'incorrect work')
    return dict(omma=o,qmma=q,ops=ops,words=510*8192)
def case(xs,truth,n):
    mat,desc=xs
    need(truth.shape==(510,128,64) and truth.dtype=='<f4','output geometry')
    need(mat.shape==(510,3,16,32,4) and desc.shape==(510,9),'input geometry')
    need(len(np.unique(desc[:,:8]))==6 and np.all((mat[:,1:]&0xc3c3c3c3)==0),'masks/padding')
    need(mat.dtype==desc.dtype==U and all(x.flags.c_contiguous for x in xs),'type and stride')
    need(type(n) is int and n in (1,N) and truth.flags.c_contiguous,'length/stride')
    check_cross(mat,desc)
    wire=describe(mat,desc,truth,n)
    return xs,dict(wire36=wire,kind='fp',rounds=n,grid=[510,1],outputs=[(truth.nbytes,sha(truth))],
                   inputs=list(map(sha,xs)),ops=totals('q0',n)['ops'])
def decode64(raw,meta):
    # Independent byte coordinates, not a reshape inverse of the reference encoder.
    # Each 4-byte A packet represents two 2:4 groups. Each 4-byte B packet
    # represents one logical group. Metadata is repeated over all columns here.
    need(raw.shape[1:]==(16,32,4) and raw.dtype==U,'lane packet')
    need(not (raw&0xc3c3c3c3).any(),'nonzero K64 nibble padding')
    need(np.all(meta==(meta&15)*0x11111111),'non-repeated nibble')
    lo=meta&3;hi=(meta>>2)&3
    need((lo<hi).all(),'illegal 2:4 pair')
    z=len(raw)
    r,k=np.indices((128,32))
    rb=r//16
    lane=4*(r%8)+(k%16)//4
    word=(r%16)//8+2*(k//16)
    ac=(raw[:,rb,lane,word]>>(2+8*(k%4)))&15
    nz=np.stack((lo,hi),axis=-1)
    ind=nz[:,rb,k%2].astype('i4')+4*(k//2)
    a=np.zeros((z,128,64),np.int32)
    np.put_along_axis(a,ind,VAL[ac],axis=2)
    c,j=np.indices((64,64))
    bc=(raw[:,8+c//8,4*(c%8)+(j%16)//4,j//16]>>(2+8*(j%4)))&15
    return a,VAL[bc]
def probe(seed=350321):
    """One full 510 CTA fixture, no scoring. Each pair and half covers every K.
    A basis spans all 14 non-zero E2M1 codes, both signs and both valid scales.
    A second group uses dense signed B. q16 and q0 must each reproduce the
    same independent dense oracle before q5 is ever measured.
    """
    rng=np.random.default_rng(seed)
    p=np.zeros((510,3,16,32,4),U);d=np.empty((510,9),U)
    gold=np.empty((510,128,64),'<f4')
    coverage=set()
    for base in range(0,510,10):
        sl=slice(base,base+10)
        i=np.arange(base,base+10)
        codes=np.array([1,2,3,4,5,6,7,9,10,11,12,13,14,15],'u1')
        ac=rng.choice(codes,(10,128,64))
        bc=rng.choice(codes,(10,64,128))
        pairs=(i[:,None]%6+np.arange(8)[None,:])%6
        bits=PAIRS[pairs]
        d[sl,:8]=(bits[:,:,0]+4*bits[:,:,1]).astype(U)*0x11111111
        scale=(i//12)%2
        d[sl,8]=np.where(scale,0x7f7f7f7f,0x7e7e7e7e)
        for b,which in enumerate(i):
            if which>=384:continue
            half=(which//6)%2
            bc[b]=0
            col=np.arange(64)
            bc[b,col,64*half+col]=np.where((col+which)%2,10,2)
            for m in pairs[b]: coverage.add((int(m),int(half),int(scale[b])))
        # Oracle before packing. Select complete pairs in each group of eight.
        full=np.zeros((10,128,128),np.int32)
        row=np.arange(128)[:,None];k=np.arange(64)[None,:]
        dest=8*(k//4)+2*bits[:,row//16,(k//2)%2]+k%2
        np.put_along_axis(full,dest,VAL[ac],axis=2)
        dot=full.astype('f8')@VAL[bc].astype('f8').swapaxes(1,2)
        gold[sl]=dot*(np.where(scale,0.5,0.125)[:,None,None])
        p[sl,0]=ref.encode(ac,bc,4)
        aq=ac.reshape(10,128,16,2,2).swapaxes(3,4).reshape(10,128,64)
        for half in (0,1):
            ix=REORDER[64*half:64*(half+1)]
            tile=ref.encode(aq[:,:,32*half:32*(half+1)],bc[:,:,ix],8)
            p[sl,half+1]=tile
            left,right=decode64(tile,d[sl,:8])
            need(np.array_equal(left,full[:,:,ix]),'A lane or ordered metadata')
            need(np.array_equal(right,VAL[bc][:,:,ix]),'B lane or K permutation')
            need(np.all((left.reshape(10,128,16,4)!=0).sum(3)==2),'2:4')
        left,right=ref.decode(p[sl,0],d[sl,:8],4)
        need(np.array_equal(left,full) and np.array_equal(right,VAL[bc]),'K128 oracle')
    need(len(coverage)==24,'incomplete mask/scale/half coverage')
    need(len({sha(v) for v in gold})==510,'repeated CTA')
    return (p,d),gold
def layout():
    return case(*probe(),1)
def full(seed):
    need(type(seed)==int and 2**63<=seed<2**64,'seed')
    return case(*ref.witness(seed,N),N)
def test():
    (p,d),gold=probe()
    host=case((p,d),gold,1)
    # Deliberate mutations in copies: neither the device nor a reference is rewritten.
    caught=[]
    for mode in ('A_byte','B_byte','pad','meta','missing_plane','sign','lane','wrong_scale'):
        sl=slice(384,391)
        tile=p[sl,1].copy();m=d[sl].copy()
        if mode=='A_byte':tile[:,0,0,0]^=4
        elif mode=='B_byte':tile[:,8,0,0]^=4
        elif mode=='pad':tile[:,0,0,0]|=0x40
        elif mode=='meta':m[:,0]=np.where(m[:,0]==0x44444444,0x88888888,0x44444444)
        elif mode=='missing_plane':tile[:]=0
        elif mode=='sign':tile[:,0,0,0]^=32
        elif mode=='lane':tile[:,1,[1,2]]=tile[:,1,[2,1]]
        elif mode=='wrong_scale':m[:,8]^=0x01010101
        try:
            a,b=decode64(tile,m[:,:8]);e,f=decode64(p[sl,2],m[:,:8])
        except ValueError as ex:
            if mode=='pad' and 'nibble' in str(ex):caught.append(mode);continue
            raise
        raw=a@b.swapaxes(1,2)+e@f.swapaxes(1,2)
        scale=np.where(m[:,8]==0x7f7f7f7f,0.5,0.125)
        need(not np.array_equal(gold[sl],raw*scale[:,None,None]),mode+' undetected')
        caught.append(mode)
    return dict(device_tested=False,abi_verified=None,patterns=24,identity_ctas=384,
                signed_dense_ctas=126,words=gold.size,negative_tests=caught,spec=host[1])
if __name__=='__main__':print(json.dumps(test(),indent=2))
