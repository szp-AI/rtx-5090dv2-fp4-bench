"""Generate synthetic seven-bit panels and compare each full K128 prefix on CPU."""
from pathlib import Path
import os,sys,json,time
for name in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:os.environ[name]='1'
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build84 import need,digest,enc,HERE
M,N=17*160,10*256
def sha(x):
    need(x.flags.c_contiguous,'contiguous')
    return digest(memoryview(x).cast('B'))
def values(rng,n,pairs):
    bases=rng.integers(-32,32,(n,128),dtype='i1')
    x=np.empty((n,len(pairs)),dtype='u1')
    for p in range(0,len(pairs),512):
        a,b=pairs[p:p+512].T
        x[:,p:p+512]=64+bases[:,a]-bases[:,b]
    need(x.min()>=1 and x.max()<=127,'input range')
    return x
def make(seed,steps):
    need(type(seed) is int and 0<=seed<2**63 and type(steps) is int and 1<=steps<=512,'input specification')
    rng=np.random.default_rng(seed)
    pr=rng.integers(0,128,(steps*128,4),dtype='u1')
    for lo,hi in [(0,1),(2,3)]:
        same=pr[:,lo]==pr[:,hi]
        pr[same,hi]=(pr[same,hi]+8)%128
    return values(rng,M,pr[:,:2]),values(rng,N,pr[:,2:])
def pack(a,b):
    steps=a.shape[1]//128
    need(a.shape==(M,128*steps) and b.shape==(N,steps*128),'shape')
    # Transposed multiply. The logical A rows are MMA columns.
    x=a.reshape(34,10,8,steps,4,2,4,4).transpose(0,3,4,1,2,6,5,7).copy()
    y=b.reshape(40,4,2,8,steps,4,2,4,4).transpose(0,4,5,1,3,7,6,2,8).copy()
    return x,y
def verify_pack(a,b,x,y):
    k=a.shape[1]//128
    x=x.reshape(34,k,4,10,32,2,4)
    y=y.reshape(40,k,4,4,32,4,4)
    for lane in range(32):
        g,h=divmod(lane,4)
        for word in range(2):
            pos=word*16+h*4
            v=a[g::8,:].reshape(34,10,k,4,32)[:,:,:,:,pos:pos+4]
            need(np.array_equal(v.transpose(0,2,3,1,4),x[:,:,:,:,lane,word]),'column bytes')
        for word in range(4):
            pos=(word//2)*16+h*4
            v=b[g+(word%2)*8::16,:].reshape(40,4,k,4,32)[:,:,:,:,pos:pos+4]
            need(np.array_equal(v.transpose(0,2,3,1,4),y[:,:,:,:,lane,word]),'row bytes')
def normal_fold(c):
    v=c.reshape(17,2,5,2,8,10,4,8,4,2)
    z=np.bitwise_xor.reduce(v,axis=(2,3,7,9))
    return z.transpose(0,3,1,4,2,5).reshape(170,256)
def advance(dst,v):
    dst[:]=((dst<<13)|(dst>>19))^v
def combine(v):
    return (v[:,0]^v[:,1]).reshape(10,4,4,17,2,8).transpose(3,0,4,1,5,2).reshape(170,256)
def seven(x,y,parts,c):
    # Each x and y row here has 128 entries. Passes use 64 on each side.
    x=x.reshape(40,2,32,2,64)
    y=y.reshape(34,2,40,2,64)
    x0,x1,x2,x3=(x[:,i,:,j].reshape(-1,64) for i,j in ((0,0),(0,1),(1,0),(1,1)))
    y0,y1,y2,y3=(y[:,j,:,i].reshape(-1,64) for i,j in ((0,0),(0,1),(1,0),(1,1)))
    for i,(ax,by) in enumerate([(x0+x3,y0+y3),(x2+x3,y0),(x0,y1-y3),(x3,y2-y0),
                              (x0+x1,y3),(x2-x0,y0+y1),(x1-x3,y2+y3)]):
        z=ax @ by.T
        parts[i]+=z.astype('<i4').view('<u4')
    t0,t1,t2,t3,t4,t5,t6=parts
    mixed=np.zeros((40,2,8,34,4,2),dtype='<u4')
    for i,q in enumerate([t0+t3-t4+t6,t2+t4,t1+t3,t0-t1+t2+t5]):
        r,s=divmod(i,2)
        tile=q.reshape(40,32,34,40).transpose(2,3,0,1)
        ref=c.reshape(34,80,40,64)[:,s*40:s*40+40,:,r*32:r*32+32]
        need(np.array_equal(ref,tile),'running C differs')
        # Two K780 column halves of 16 per 32, within each 64. Each
        # half returns separate low/high lane parities before the exchange.
        v=q.reshape(40,2,2,8,34,5,4,2)
        mixed^=np.bitwise_xor.reduce(v,axis=(2,5))
    return mixed[:,:,::2]^mixed[:,:,1::2]
def output(c,history):
    z=np.empty((170,40960+4096),dtype='<u4')
    z[:,:40960]=c.reshape(17,160,10,256).transpose(0,2,1,3).reshape(170,40960)
    z[:,40960:]=history.transpose(1,0,2).reshape(170,4096)
    return z
def reference(a,b,seven_check,progress=False):
    k=a.shape[1]//128
    need(a.shape==(M,128*k) and b.shape==(N,k*128) and 1<=k<=512,'shape')
    need(a.min()>=1 and b.min()>=1 and a.max()<128 and b.max()<128,'input range')
    need(128*127**2<2**24 and 64*254**2<2**24 and k*64*254**2<2**31,'exact math')
    c=np.zeros((M,N),dtype='<u4')
    hist=np.zeros((16,170,256),dtype='<u4')
    if seven_check:
        parts=np.zeros((7,1280,1360),dtype='<u4')
        halves=np.zeros((16,40,2,4,34,4,2),dtype='<u4')
    tick=time.monotonic()
    for j in range(k):
        yy=a[:,128*j:128*j+128].astype('f4')
        xx=b[:,128*j:128*j+128].astype('f4')
        c+=(yy @ xx.T).astype('<u4')
        h=j%16
        advance(hist[h],normal_fold(c))
        if seven_check:
            v=seven(xx,yy,parts,c)
            advance(halves[h],v)
            need(np.array_equal(combine(halves[h]),hist[h]),'running history differs')
        if progress and ((j+1)%64==0 or j==0 or j+1==k):
            print('compared',j+1,k,round(time.monotonic()-tick,2),flush=True)
    return output(c,hist)
def prepare(seed,k,check=True,progress=False):
    a,b=make(seed,k)
    x,y=pack(a,b)
    if check:verify_pack(a,b,x,y)
    z=reference(a,b,check,progress)
    doc=dict(seed=str(seed),steps=k,k=k*128,buffer=[sha(v) for v in [x,y,z]],sizes=[v.nbytes for v in [x,y,z]],
        unpacked=[sha(a),sha(b)],words=z.size,mac=170*40960*k*128,checked_bytes=x.nbytes+y.nbytes,
        matrix_prefixes=170*40960*k,history_updates=170*256*k)
    for v in (x,y,z):v.flags.writeable=False
    return doc,(x,y,z)
def main():
    need(len(sys.argv)==3,'seed and K128 groups')
    seed,k=map(int,sys.argv[1:])
    note,_=prepare(seed,k,True,True)
    print(enc(note).decode())
if __name__=='__main__':main()
