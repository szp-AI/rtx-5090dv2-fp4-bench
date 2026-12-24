"""Independent reference on all four 160x256 tiles. CPU only, NumPy.
Test layout and signed operands informed by a separate 2026-12-24 CPU review.
"""
from pathlib import Path
import numpy as np
import hashlib, json
def digest(x):
    return hashlib.sha256(x.tobytes()).hexdigest()

def full(k,correction=False):
    # The basis rows and index stream are generated in host order.
    rng=np.random.default_rng(780+k)
    a,b=[rng.integers(0,64,(r//16,128,16),dtype=np.uint8).astype(np.int16) for r in (320,512)]
    idx=rng.integers(0,128,(k,4),dtype=np.uint32)
    for j in (0,2):
        dup=idx[:,j]==idx[:,j+1]
        idx[dup,j+1]=(idx[dup,j+1]+8)%128
    y,x=np.ogrid[:320,:512]
    lane=4*(y%8)+(x%8)//2
    warp=(y%160//80)*4+(x%256//64)
    tile=(y//160)*2+x//256
    dest=((tile*8+warp)*32+lane).ravel()
    if not np.all(np.bincount(dest)==160):raise ValueError('lane layout')
    order=np.argsort(dest,kind='stable').reshape(1024,160)
    acc=np.zeros((320,512),np.uint32)
    hist=np.zeros((16,1024),np.uint32)
    def mat(basis,p,q):
        return np.ascontiguousarray((64+basis[:,p]-basis[:,q]).transpose(0,2,1).reshape(-1,128),np.float64)
    for off in range(0,k,128):
        u,v,r,s=idx[off:off+128].T
        aa,bb=mat(a,u,v),mat(b,r,s)
        # The nonzero correction subtracts 1 per byte on the last row, first 64 K terms.
        if correction and off==0:aa[-1,:64]-=1
        delta=aa@bb.T
        if off in (0,k-128):
            for i,j in [(0,0),(159,255),(160,256),(319,511)]:
                if delta[i,j]!=sum(int(x)*int(y) for x,y in zip(aa[i],bb[j])):raise ValueError('CPU dot')
        acc+=delta.astype(np.uint32)
        v=hist[off//128%16]
        v[:]=((v<<13)|(v>>19))^np.bitwise_xor.reduce(acc.ravel()[order],axis=1)
    return np.ascontiguousarray(hist.reshape(16,4,8,32).transpose(1,0,2,3),dtype='<u4')

def references():
    out={}
    for k in (8192,16384,32768,65536):
        for corr in (False,True):
            buf=full(k,corr)
            out[f'{k}_{int(corr)}']=digest(buf)
    return out
if __name__=='__main__':
    data=references()
    old=json.loads(Path(__file__).with_name('k780_idle_fixed.json').read_text('ascii'))
    for r in old['verify']:
        if data[str(r['K'])+'_0']!=r['digest']:raise ValueError('old device mismatch')
    print(json.dumps(data,indent=2))
