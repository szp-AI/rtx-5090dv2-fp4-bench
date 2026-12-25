"""Full CPU calculation for the *synthetic* K780 diagnostic geometries.
Uses 128-term dot products. No driver, NVRTC, miner jobs or device API.
"""
import os
for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):
    os.environ[key]='3'
from pathlib import Path
import hashlib, json, gzip, time
import numpy as np
from k780_device import reorder

def sha(x):return hashlib.sha256(x).hexdigest()
def check(ok,msg):
    if not ok:raise ValueError(msg)

def data():
    g=np.random.default_rng(81131)
    a,b=[g.integers(0,64,(v//16,128,16),dtype=np.uint8) for v in (5440,1280)]
    q=g.integers(0,128,(20480,2,2),dtype=np.uint32)
    for i in (0,1):
        f=q[:,i]
        dup=f[:,0]==f[:,1]
        f[dup,1]=(f[dup,1]+8)%128
    return a.astype(np.int16),b.astype(np.int16),reorder(q).reshape(-1,4)

def part(values,j,k):
    m=values[:,j,:]-values[:,k,:]+64
    return np.ascontiguousarray(m.transpose(0,2,1).reshape(-1,128),np.float32)

def sequence(a,b,pairs,steps,masked,keep):
    mat=np.zeros((5440,1280),np.uint32)
    words=np.zeros((16,170,8,32),np.uint32)
    for j in range(steps//4):
        t=j&(steps//4-1) if masked else j
        x,y,u,v=pairs[t*128:(t+1)*128].T
        left,right=part(a,x,y),part(b,u,v)
        # Exact positive integer sums below 128*127**2 < 2**24.
        delta=left@right.T
        if j%16==0:
            for row,col in [(0,0),(173,67),(5439,1279)]:
                check(delta[row,col]==sum(int(k)*int(l) for k,l in zip(left[row],right[col])),'dot')
        np.add(mat,delta.astype(np.uint32),out=mat)
        fold=np.bitwise_xor.reduce(mat.reshape(34,2,10,8,1280),axis=2)
        fold=np.bitwise_xor.reduce(fold.reshape(34,2,8,5,4,8,4,2),axis=(5,7))
        fold=fold.transpose(0,3,1,4,2,5).reshape(170,8,32)
        out=words[j%16]
        out[:]=((out<<13)|(out>>19))^fold
        if (j+1)*4 in keep:
            yield (j+1)*4,np.ascontiguousarray(words.transpose(1,0,2,3),dtype='<u4')

def main():
    base=Path(__file__).resolve().parent
    geo=json.loads(gzip.decompress((base/'k780_progress.json.gz').read_bytes()))['timing']['geometry']
    a,b,pairs=data()
    checkpoints=(384,512,640)
    exact={}
    for s,arr in sequence(a,b,pairs,640,False,checkpoints):
        check(sha(arr)==geo[str(s//64)]['correct'],('exact',s,sha(arr)))
        exact[s]=arr
        print('natural order',s,arr.size,sha(arr),flush=True)
    for s in checkpoints:
        alt=exact[s] if s==512 else next(sequence(a,b,pairs,s,True,[s]))[1]
        g=geo[str(s//64)]
        diff=int(np.count_nonzero(alt!=exact[s]))
        check(sha(alt)==g['original'] and diff==g['diff'],('mask',s,sha(alt)))
        print('masked',s,diff,sha(alt),flush=True)
    print('full CPU replay PASS')
if __name__=='__main__':main()
