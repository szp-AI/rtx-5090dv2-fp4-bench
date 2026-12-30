"""CPU reference for three public examples and fixed within-warp substitutions.
Only the K128 words of those examples are consumed.
"""
from pathlib import Path
import sys,json,itertools
sys.path.insert(0,str(Path(__file__).resolve().parent))
import route101 as p
from route101 import HERE,need,sha,enc,readplane,MASK,LUT
REVISION='ce2e975d67328139142288d7b70941bf496b9e7a'
# Input and FP32 hashes for 2, 32768 and 65536 updates from
# validation-20261228/{scale_bytes,column_marks}.json in REVISION.
PUBLIC=[["4e718d107a6faca6282865e4c2deb2164046af3a4459cd5c5f562cd3aed745a9","c223a18d75f98136fa66a972e92a686bfc6cf62105693924ccbee522ebb17873","779cb6fdb3142e46eb5ac533150e9357c1244b6043d55f4a14537fd74a93f103","b799bacef0a4a3271e0160e59075cad276b021c542b26d973346dbf919c3ee35"],
        ["187302b3cc592305a27f90531e5344f4ec47242b6194dcd1ab7b9c39168b8932","72c0100d7f0ad0c591ca1fc4e1d015da13655b89982969a09a32eeb3fdaf056b","ea18a11aac67fa73663fed646397d6b740070e6d5c9710c0b0ee919d0000a39d","1c168814e7e12348dc6a274b25ebdb01c80ac4e79b1b2d42a48d3050c17bc40c"],
        ["dcf9d3c51ddc7b1847c3b58405f9906d2bf38f732540d3bc89ce75a2c116313b","c693da4859920c5b716e89442b4b179eb0cc093f06eca36403f1b0e72c1c62fb","337a205cb650238019e33db76f719ab43d8115b81aa756de6bd21c4dd7212f8a","b7a0e6a27c74f8de0d6e8a7dc9b0e9044b973421fb5a71b57135bc72b0eb950a"]]
def product(a,b):
    u=0
    for j in range(4):
        if b>>j&1:u^=a<<j
    for j in range(6,3,-1):
        if u>>j&1:u^=19<<(j-4)
    return u
def name(f,x):return (f&15)^product(x,(f//16)%16)^product(product(x,x),f//256)
def earlier(z):
    import numpy as np
    i,r=np.ogrid[:510,:128]
    x=np.full((510,3,16,32,4),0x11111111,dtype='<u4')
    desc=np.zeros((510,9),'<u4')
    desc[:,:8]=np.array(MASK,'<u4')[(i+np.arange(8))%6]*0x11111111
    desc[:,8]=0x7e7f7d7c if z==1 else 0x7f7e7d7c
    left=1+8*((i%7+r%3)%2)
    p.stores(x,0,True,np.broadcast_to(left[:,:,None],(510,128,64)))
    col=np.arange(64)
    if z==2:
        bits=np.array([name(k,j) for k in range(4080) for j in range(8)]).reshape(510,64)
    else:
        pattern=np.array([0,10,12,6])[col%4]
        bits=pattern^(15*((i//3+col//4)%2))
    right=1+8*((bits[:,:,None]>>(np.arange(128)//32))&1)
    p.stores(x,0,False,right)
    return x,desc
def calc(x,d):
    import numpy as np
    a,b=readplane(x,d[:,:8]&15,0)
    lut=np.array(LUT,'<f4')
    e=((d[:,8,None]>>(8*np.arange(4)))&255)-127
    coeff=np.ldexp(np.ones(e.shape,'<f4'),2*e-2).repeat(32,axis=1)
    return lut[a]@(lut[b]*coeff[:,None,:]).transpose(0,2,1)
def faults(x,d,y,detail=False):
    import numpy as np
    counts=[]
    for a,m,b in [(1,0,0),(0,1,0),(1,1,0),(0,0,1)]:
        v=x.copy();k=d.copy()
        if a:v[:,0,[0,3]]=x[:,0,[3,0]]
        if m:k[:,[0,3]]=d[:,[3,0]]
        if b:v[:,0,[8,9]]=x[:,0,[9,8]]
        mismatch=(calc(v,k)!=y)
        # Only the warp at the top left of each panel uses the wrong sources.
        region=mismatch[:,:64,:32]
        counts.append(region.copy() if detail else int(region.sum()))
    return counts
def generate():
    import numpy as np
    old=[];new=[]
    for z in range(3):
        x,d=earlier(z)
        y=calc(x,d)
        hashes=[sha(x.tobytes()+d.tobytes())]+[sha((y*np.float32(t)).tobytes()) for t in (2,32768,65536)]
        need(hashes==PUBLIC[z],'public fingerprints '+str(z))
        need(np.array_equal(x[:,0,0],x[:,0,3]) and np.all(d[:,0]!=d[:,3]),'48 rows apart')
        counts=faults(x,d,y)
        need(counts==[0,0,0,522240*int(z==2)],'public substitutions')
        old.append(counts)
    hits=np.zeros((4,510,64,32),dtype="u1")
    for j in range(7):
        (x,d),u,v=p.make(0,j)
        y=calc(x,d)
        need(np.array_equal(y*2,u) and np.array_equal(y*65536,v),'both loops')
        masks=np.array(faults(x,d,y,True))
        new.append([int(x.sum()) for x in masks])
        hits+=masks
    hist=[np.bincount(a.ravel(),minlength=8).tolist() for a in hits]
    need(new[0][0]==0 and all(h[0]==522240 and h[1]==0 and sum(h[2:])==522240 for h in hist),'different operand indices')
    return dict(revision=REVISION,verified=PUBLIC,swaps=['A','mask','A+mask','B'],old=old,coordinates=new,histogram=hist,
        positions=522240,words=p.WORDS,device=False)
if __name__=='__main__':
    f=HERE/'swap101.json'
    need(sys.argv[1:] in ([],['--create'],['--replay']),'mode')
    if len(sys.argv)>1:
        data=enc(generate())+b'\n'
        if sys.argv[1]=='--create':
            with f.open('xb') as w:w.write(data)
        need(data==f.read_bytes(),'replay')
    v=json.loads(f.read_bytes())
    need(v['verified']==PUBLIC and v['revision']==REVISION,'source')
    print('Swaps',v['old'],v['coordinates'],v['histogram'])