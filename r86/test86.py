"""Corrupt the representations separately from the immutable descriptor proof."""
from pathlib import Path
import sys,json,struct
sys.path.insert(0,str(Path(__file__).resolve().parent))
import layout86 as v
def reject(fn,*args):
    try:fn(*args)
    except ValueError:return 1
    raise ValueError('accepted damaged case')
def checks():
    # Construct single-panel synthetic constants with each of the six support masks.
    import numpy as np
    count=0
    for m in v.MASK:
        data=np.full((1,3,16,32,4),0x04040404,dtype='<u4')
        data[:,0]=0x11111111
        meta=np.full((1,9),m*0x11111111,dtype='<u4');meta[:,8]=0x7f7f7f7f
        c=np.full((1,128,64),32,dtype='<f4')
        q=v.verify(data,meta,c,1)
        v.need(q['physical']==2048 and q['reordered']==4096 and q['quarters'][2] in (0,4096),'fixture')
        for f in [0,1,2]:
            for frag in [0,7,8,15]:
                for pos in [(0,0),(31,3)]:
                    p=(0,f,frag,*pos)
                    for flip in ([1,8,0x80000000] if f==0 else [1,2,4,32,64,128,1<<31]):
                        data[p]^=np.uint32(flip)
                        count+=reject(v.verify,data,meta,c,1)
                        data[p]^=np.uint32(flip)
        for k in range(9):
            old=meta[0,k].copy()
            for replacement in [0,0x11111111,0x55555555,0xbbbbbbbb,0xffffffff]:
                meta[0,k]=replacement
                count+=reject(v.verify,data,meta,c,1)
            meta[0,k]=old
        for scale in [0x7e7e7e7e,0x7f7f7f00]:
            meta[0,8]=scale
            count+=reject(v.verify,data,meta,c,1)
        meta[0,8]=0x7f7f7f7f
        for pos in [0,4096,8191]:
            raw=c.reshape(-1).view('<u4');raw[pos]^=np.uint32(1)
            count+=reject(v.verify,data,meta,c,1)
            raw[pos]^=np.uint32(1)
        v.verify(data,meta,c,1)
    v.need(count==1116,'count')
    return count
if __name__=='__main__':
    print('Rejected',checks(),'layout or value faults')
