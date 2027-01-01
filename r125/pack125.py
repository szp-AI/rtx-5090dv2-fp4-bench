"""Physical sparse E2M1 inputs. Nonnegative integer dot products and exact binary scales."""
import os,sys,json
from pathlib import Path
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from arc125 import HERE,need,sha,enc,axis,describe,WORDS
ROOT=HERE.parent if (HERE.parent/'r101').is_dir() else HERE.parent/'release'
def pin(k,h):
    f=ROOT/k
    need(not f.is_symlink() and sha((f/'SHA256SUMS').read_bytes())==h,'source seal')
    for line in (f/'SHA256SUMS').read_text('ascii').splitlines():
        dg,w=line.split('  ')
        need(Path(w).name==w and not (f/w).is_symlink() and sha((f/w).read_bytes())==dg,'source')
pin('r86','db9e8f612469d50590c413b0f6f9cd87aff5e71ad55c6138fd146225eea7f3e0')
pin('r101','cb8fbf1e0ee78cc6a218abcfdaa533d4f1072dcae44145c6829d819aab5db28e')
sys.path.insert(0,str(ROOT/'r101'))
from route101 import LUT,stores,readplane
def digits():
    # First thirty products use weight 6, last four weight 1. Values in LUT are doubled.
    reachable={0:()}
    for pos in range(34):
        weight=6 if pos<30 else 1
        nxt={}
        for n,row in reachable.items():
            for k in range(7,0,-1):
                if weight*LUT[k]%2:continue
                v=n+weight*LUT[k]//2
                if v<=1000:nxt.setdefault(v,row+(k,))
        reachable=nxt
    need(all(i in reachable for i in range(128,1001)),'code span')
    return reachable
def matrix(k):
    import numpy as np
    need(type(k) is int and 0<=k<4,'axis')
    source=axis('row' if k<2 else 'col')
    n=128 if k<2 else 64
    groups=np.arange(510)%17 if k<2 else np.arange(510)//17
    points=np.array([v[:3] for v in source],dtype='<i4').reshape(-1,n,3)[groups]
    t=points[:,:,k%2];expo=points[:,0,2]*(1 if k%2==0 else -1)
    need(np.all(expo%2==0) and np.max(np.abs(expo))<=60,'scales')
    return t,expo
def make(k):
    import numpy as np
    t,e=matrix(k)
    codes=digits()
    table=np.zeros((1001,34),'u1')
    for key,row in codes.items():table[key]=row
    # Metadata 0x4 selects pairs 0,1. B uses positions 0..3 in each group of eight.
    x=np.zeros((510,3,16,32,4),'<u4')
    d=np.full((510,9),0x44444444,'<u4')
    d[:,8]=(127+e//2).astype('<u4')*np.uint32(0x01010101)
    a=np.full((510,128,64),2,'u1')
    b=np.zeros((510,64,128),'u1')
    fixed=np.array([7]*30+[2]*4,'u1')
    lanes=np.arange(34);c=(lanes//4)*8+lanes%4
    a[:,:,:34]=table[t] if k<2 else fixed
    b[:,:,c]=fixed if k<2 else table[t]
    for left,v in ((True,a),(False,b)):
        stores(x,0,left,v)
        # Both paths preserve the exact ordered pairs, with even and odd lanes separated.
        w=4 if left else 8
        halves=v.reshape(510,v.shape[1],16,w//2,2).swapaxes(-1,-2).reshape(v.shape)
        for i,part in enumerate(np.split(halves,2,axis=2)):stores(x,i+1,left,part)
    val=t[:,:,None] if k<2 else t[:,None,:]
    short=np.ldexp(np.broadcast_to(val,(510,128,64)).astype('<f4'),e[:,None,None]+1)
    short=np.ascontiguousarray(short,dtype='<f4')
    long=np.ascontiguousarray(np.ldexp(short,15),dtype='<f4')
    for y in (x,d,short,long):y.flags.writeable=False
    return (x,d),short,long
def verify(k,obj):
    import numpy as np
    (x,d),short,long=obj
    t,e=matrix(k)
    need(x.shape==(510,3,16,32,4) and d.shape==(510,9) and x.dtype==d.dtype=='<u4','physical shape')
    need(np.all(d[:,:8]==0x44444444) and np.all(d[:,8].astype('i8')==(127+e.astype('i8')//2)*0x01010101),'descriptor')
    meta=d[:,:8]&15
    a,b=readplane(x,meta,0)
    lut=np.array(LUT,'<f4')/2
    need(np.all(a<8) and np.all(b<8) and np.all((a!=0).reshape(-1,8).sum(axis=1)==4),'4:8')
    rev=np.arange(128).reshape(16,4,2).swapaxes(1,2).reshape(2,64)
    total=np.zeros((510,128,64),'<f4')
    for j,c in enumerate(rev):
        r,s=readplane(x,meta,j+1)
        need(np.all((r!=0).reshape(-1,4).sum(axis=1)==2) and
            np.array_equal(a[:,:,c],r) and np.array_equal(b[:,:,c],s),'reordered halves')
        total+=lut[r] @ lut[s].transpose(0,2,1)
    u=lut[a] @ lut[b].transpose(0,2,1)
    need(np.array_equal(total,u) and np.all(u==(t[:,:,None] if k<2 else t[:,None,:])),'decoded dot products')
    twice=np.asarray(LUT,'i2')
    # It suffices to combine the minimum power of two across all A rows and B columns at each K.
    def factor(z):
        h=twice[z]
        return np.where(h%2,1,np.where(h%4,2,4)).min(axis=1)
    need(np.all(factor(a)*factor(b)>=4),'integral products')
    need(np.all(u>=128) and np.all(u<=1000) and np.max(u)*16384<2**24,'leaf range')
    for buf,shift in [(short,1),(long,16)]:
        need(buf.dtype=='<f4' and buf.flags.c_contiguous and np.array_equal(buf,np.ldexp(u,e[:,None,None]+shift)) and
            buf.size==WORDS and np.all(np.isfinite(buf)) and np.all(buf>0),'reference')
    for s in [4,8,16,32]:
        leaf=np.ldexp(u,e[:,None,None])*(65536//s)
        for _ in range(s.bit_length()-1):leaf=leaf+leaf
        need(np.array_equal(leaf,long),'balanced additions')
    return dict(k=k,lo=int(u.min()),hi=int(u.max()),hashes=[sha(memoryview(z)) for z in (x,d,short,long)])
def build():
    return dict(geometry=describe(True),inputs=[verify(i,make(i)) for i in range(4)])
if __name__=='__main__':
    need(sys.argv[1:] in (['--verify'],['--write']),'operation')
    b=enc(build())+b'\n'
    f=HERE/'vectors125.json'
    if sys.argv[1]=='--write':
        with f.open('xb') as out:out.write(b)
    need(f.read_bytes()==b,'archive')
    print('4 inputs, three packed planes, short and long reference words',WORDS*8,sha(b))
