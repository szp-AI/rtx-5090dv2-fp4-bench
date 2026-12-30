"""Deterministic position labels for a sparse FP4 operand. No device API."""
from pathlib import Path
import sys,os,itertools,json,hashlib,struct
from collections import Counter
HERE=Path(__file__).resolve().parent
ROOT=HERE
sys.path.insert(0,str(ROOT))
from stream_protocol import need,encode,read,sha
import scale_bytes as old
N=4080
FILE=HERE/'column_marks.json'
# Four bit polynomial symbols. The eight coordinates form an evaluation code.
def mult(a,b):
    v=0
    while b:
        if b&1:v^=a
        a=((a<<1)^19)if a&8 else a<<1
        b>>=1
    return v
def code(i):
    need(type(i)is int and 0<=i<N,'fragment')
    p,q,r=i&15,(i>>4)&15,i>>8
    return tuple(p^mult(q^mult(r,x),x) for x in range(8))
def proof():
    book=[code(i)for i in range(N)]
    weights=[sum((1-2*((s>>g)&1))*4**g for g in range(4))for s in range(16)]
    need(len(set(weights))==16 and 0 not in weights and max(map(abs,weights))*65536<2**24,'exact distinct')
    moments=[]
    for k in range(4):
        count=0
        for cols in itertools.combinations(range(8),k):
            groups=Counter(tuple(s[j]for j in cols)for s in book)
            count+=sum(n*(n-1)//2 for n in groups.values())
            if k==3:need(len(groups)==N,'three columns determine source')
        moments.append(count)
    # Count unordered pairs equal in exactly two, one or zero positions.
    need(moments[3]==0,'minimum distance')
    eq2=moments[2];eq1=moments[1]-2*eq2;eq0=moments[0]-eq1-eq2
    need(all(len({s[col] for s in book[j:j+8]})==8 for j in range(0,N,8)for col in range(8)),
         'single panel separation')
    return dict(fragments=N,weights=weights,code=sha(bytes(t for s in book for t in s)),
                moments=moments,distances=[eq2,eq1,eq0],same_panel=510*28)
def compute(dest=None):
    import numpy as np
    p=proof()
    oldtable=read(ROOT/'scale_bytes.json')
    # Directly overwrite the K128 B fragments in copies of one of the old fixtures.
    payload=bytearray(old.pack(old.SCALES[0]))
    raw=np.frombuffer(payload,dtype='<u4',count=6144*510).reshape(510,6144)
    proof_old=[]
    for j,sf in enumerate(old.SCALES):
        b=old.pack(sf)
        x=np.frombuffer(b,dtype='<u4',count=6144*510).reshape(510,6144)[:,1024:2048].reshape(510,8,128)
        need(np.all(x==x[:,0:1,:]),'identical B fragments in prior scale test')
        proof_old.append(sha(b))
    need(all(h in json.dumps(oldtable)for h in proof_old),'earlier fixtures')
    labels=np.array([code(i)for i in range(N)],dtype='i4').reshape(510,64)
    for w in range(1024):
        raw[:,1024+w]=np.where((labels[:,w//16]>>(w%4))&1,0x99999999,0x11111111)
    blob=bytes(payload)
    scales,groups=old.dots(blob)
    total=old.sum_groups(groups,scales,scales)
    panel=np.arange(510)[:,None,None]
    row=np.arange(128)[None,:,None]
    sign=1-2*((row+row//3+panel%7)%2)
    expected=sign*np.asarray(p['weights'])[labels[:,None,:]]
    need(np.all(total==16*expected) and total.shape==(510,128,64),'full physical products')
    files={}
    def emit(name,data):
        files[name]=sha(data)
        if dest is not None:
            path=dest/name
            if not path.exists():
                with path.open('xb')as f:f.write(data)
            need(path.read_bytes()==data,'existing file differs')
    emit('set2.bin',blob)
    for repeats in old.REPEATS:
        ref=np.ldexp(expected.astype('<f4'),repeats.bit_length()-1-4)
        need(ref.nbytes==4*old.WORDS and np.isfinite(ref).all(),'finite full output')
        emit('set2-'+str(repeats)+'.f32',ref.astype('<f4').tobytes())
    return dict(version=1,older=proof_old,summary=p,files=files,device_runs=0,qualified=None)
def verify(d):
    need(d['version']==1 and d['summary']==proof() and d['device_runs']==0 and d['qualified']is None,'summary')
    need(sorted(d['files'])==sorted(['set2.bin']+['set2-'+str(k)+'.f32'for k in old.REPEATS]),'cases')
    need(len(d['older'])==2 and all(len(bytes.fromhex(h))==32 for h in d['older']+list(d['files'].values())),'digests')
    return d
if __name__=='__main__':
    q=verify(read(FILE))
    if len(sys.argv)>1:
        path=Path(sys.argv[1]);path.mkdir(exist_ok=True)
        need(compute(path)==q,'word reference')
    print('B fragments and distances 6/7/8:',N,q['summary']['distances'])
