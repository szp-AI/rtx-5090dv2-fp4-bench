"""Generate dense signed matrices first, then independently pack three layouts."""
from pathlib import Path
import ctypes as c,sys,os,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from replay88 import load,P,U
from bind88 import need,sha,enc,MASKS,HERE
N=6
def original(np,case):
    g=np.random.Generator(np.random.PCG64(3012081+case))
    a=g.integers(0,2,(N,128,128),dtype=np.int32)*2-1
    b=g.integers(0,4,(N,64,128),dtype=np.int32)
    b=np.array([-2,-1,1,2],np.int32)[b]
    if case in (0,1):a.fill(1 if case==0 else -1);b.fill(2)
    if case==2:a.fill(1);b[:,:,::2]=1;b[:,:,1::2]=-1
    if case==3:a[:,:,::2]=1;a[:,:,1::2]=-1
    d=np.empty((N,9),'<u4');d[:,8]=0x7f7f7f7f
    for i,sel in enumerate(MASKS):
        base={sel&3,sel>>2}
        for j in range(128):
            pos={0,1,2,3}-base if j>=64 else base
            l,h=sorted(pos)
            d[i,j//16]=(l+4*h)*0x11111111
            for k in range(8):
                if k//2 not in pos:a[i,j,k::8]=0
    need(np.all(np.count_nonzero(a,axis=2)==64),'occupancy')
    return a,b,d
def pack(np,a,b):
    # Inverse transformation, by lane group and register instead of input k.
    v=np.zeros((N,3,16,32,4),'<u4')
    perm=np.arange(128).reshape(16,4,2).transpose(0,2,1).ravel()
    for p in range(3):
        order=perm[64*(p-1):64*p] if p else np.arange(128)
        aa=a[:,:,order];bb=b[:,:,order]
        left=aa[aa!=0].reshape(N,128,-1)
        for side,r in enumerate([left,bb]):
            y=(np.abs(r)+8*(r<0)).astype('<u4')
            width=4 if p else 8
            for lane in range(32):
                row=lane//4;quarter=lane%4
                for reg in range(4):
                    rows=np.arange(8)*(8 if side else 16)+row+(0 if side else 8*(reg%2))
                    first=(quarter+4*(reg if side else reg//2))*width
                    z=v[:,p,8*side:8*(side+1),lane,reg]
                    for k in range(width):
                        z|=y[:,rows,first+k]<<(8*k+2 if p else 4*k)
    return v
def data(np,fn):
    records=[]
    for case in range(6):
        a,b,d=original(np,case)
        target=(a.astype('<i8') @ b.astype('<i8').transpose(0,2,1)).astype('<f4')*np.float32(16384)
        wire=pack(np,a,b)
        tag=sha(wire.tobytes()+d.tobytes())
        ref=target.view('<u4').reshape(-1)
        out=np.full(ref.size+2*64,0x7fc05123,'<u4')
        bins=np.zeros(16,'<u8')
        for mode in (0,1):
            out.fill(0x7fc05123)
            need(fn(wire.ctypes.data,d.ctypes.data,N,mode,out[64:].ctypes.data,bins.ctypes.data)==0,'valid inputs')
            need(sha(wire.tobytes()+d.tobytes())==tag and np.array_equal(out[64:-64],ref),'external dot product')
            need(np.all(out[:64]==0x7fc05123) and np.all(out[-64:]==0x7fc05123),'boundary')
            need(bins.tolist()==[2048 if i in MASKS else 0 for i in range(16)],'mask coverage')
        records.append(dict(case=case,words=ref.size,wire=tag,ref=sha(ref.tobytes()),
                            zeros=int(np.sum(ref==0)),low=int(target.min()),high=int(target.max())))
    need(records[0]['low']==2097152 and records[1]['high']==-2097152 and records[2]['zeros']==49152,'extremes')
    return dict(cases=records,scalar_and_vector=True,tests=len(records),words=sum(r['words'] for r in records))
def main():
    need(len(sys.argv)==4 and sys.argv[1] in ['--record','--verify'] and sys.flags.isolated and sys.dont_write_bytecode,'mode')
    import numpy as np
    from numpy._core._multiarray_umath import __cpu_features__ as features
    need(sys.byteorder=='little' and c.sizeof(P)==8 and features['AVX512VNNI'],'machine')
    lib=load(Path(sys.argv[2]),sys.argv[3],[('decode88',[P,P,U,U,P,P])])
    result=data(np,lib.decode88)
    raw=enc(result)+b'\n'
    path=HERE/'external88.json'
    if sys.argv[1]=='--record':
        with path.open('xb') as f:f.write(raw)
    need(raw==path.read_bytes(),'frozen results')
    print('Independent dense tests',result['words'],sha(raw))
if __name__=='__main__':main()
