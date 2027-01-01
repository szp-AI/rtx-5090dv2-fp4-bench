"""Byte reference, alignment, guard and fault tests for the CPU prefill paths."""
from pathlib import Path
from unittest.mock import patch
import sys,numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import fill138 as fast
from base138 import need,parents
def reject(*args):
    try:args[0](*args[1:])
    except ValueError:return 1
    raise ValueError('accepted invalid surface')
def small(fn,baseline):
    count=0;touched=0
    for dst in range(8):
        for src in range(8):
            for size in [0,1,4,7,8,9,15,16,17]+list(range(256,264)):
                raw=np.arange(src+size+16,dtype='u1')
                origin=raw.tobytes();gold=raw[src:src+size]
                gold.flags.writeable=False
                view=bytes(255-v for v in gold.tobytes())
                for pad in (0,1,8,15):
                    n=2*pad+size
                    b=np.full(n+dst+16,0x81,'u1')
                    h=b[dst:dst+n]
                    h.fill(0x96)
                    h[pad:pad+size]=gold
                    original=h.copy()
                    required=b'\x69'*pad+view+b'\x69'*pad
                    fn(np,h,gold,pad)
                    baseline(np,original,gold,pad)
                    need(b.tobytes()==b'\x81'*dst+required+b'\x81'*16,'outside bytes')
                    need(original.tobytes()==required and raw.tobytes()==origin,'same complement')
                    need(np.array_equal(np.bitwise_xor(h[pad:pad+size],gold),np.full_like(gold,255)),'every bit')
                    count+=1;touched+=n
    a=np.arange(96,dtype='u1');ro=a.copy();ro.flags.writeable=False
    failures=0
    for x,y,p in [(a,a,0),(a[:65],a[20:85],0),(a,a[8:-8],8),(ro,a,0),(a[::2],a[:48].copy(),0),
                  (a[:48].copy(),a[::2],0),(a,a.copy(),1),(a,a.copy(),-1),(a,a.copy(),False),
                  (a,a.copy(),1.5),(a,np.array([None],dtype='object'),0)]:
        before=a.tobytes()
        failures+=reject(fn,np,x,y,p)
        need(before==a.tobytes(),'invalid surfaces unchanged')
    for dtype in ('>u4','<u4','f4','u8'):
        gold=np.arange(7*11,dtype=dtype).reshape(7,11)
        h=np.full(gold.nbytes+2*fast.PAD,0,'u1')
        fn(np,h,gold)
        need(h.tobytes()==b'\x69'*fast.PAD+bytes(255-x for x in gold.tobytes())+b'\x69'*fast.PAD,'typed input')
    return count,touched,failures
def actual(fn,baseline):
    total=0
    for n,pad in ((18360,0),(12533760,0),(fast.BODY,fast.PAD)):
        gold=np.arange(n,dtype='u1').view('u4').reshape(-1,2)
        x=np.empty(n+pad*2,dtype='u1')
        y=np.empty_like(x)
        baseline(np,x,gold,pad)
        fn(np,y,gold,pad)
        need(x.tobytes()==y.tobytes(),'full geometry')
        total+=x.nbytes
    return total
def integration(ref,model,rx):
    active=rx.prefill
    q=model.plan.axes()
    samples=model.fixture(ref,q['trial'])
    import gzip,json
    from base138 import HERE,sha
    path=HERE/'times138.json.gz'
    if path.exists():
        obj=json.loads(gzip.decompress(path.read_bytes()))
        out=np.empty(fast.STRIDE,dtype='u1')
        for (xy,y,k),hashes in zip(samples,obj['hashes'],strict=True):
            active(np,out,y)
            need(hashes==[sha(memoryview(y)),sha(memoryview(out))],'original bytewise digest')
    # Only the isolated CPU memory model is substituted. Never call the acquisition controller here.
    with patch.object(rx,'prefill',fast.prefill):
        model.run('trial',q['trial'],samples,True)
    need(rx.prefill is active,'original receiver unchanged')
def main():
    model,rx=parents()
    for fn in (fast.invert,fast.prefill):
        print(fn.__name__,small(fn,rx.prefill),actual(fn,rx.prefill),'CPU only',flush=True)
    if len(sys.argv)>1:
        need(len(sys.argv)==2,'reference folder')
        integration(Path(sys.argv[1]).resolve(strict=True),model,rx)
if __name__=='__main__':main()
