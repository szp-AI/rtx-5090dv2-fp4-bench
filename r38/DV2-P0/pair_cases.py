"""Offline oracles for the existing DV2-Next batched INT8 and sparse FP4 binaries.
All inputs are deterministic synthetic numbers. This file never starts CUDA.
"""
import hashlib,os,sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'DV2-Next'
def sha(b):return hashlib.sha256(b).hexdigest()
def need(test,why):
    if not test:raise ValueError(why)
def pin(p,h):
    b=p.read_bytes()
    need(sha(b)==h,'digest '+p.name)
    return b
need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
pin(OLD/'screen_once.py','64c23e49c7f7d92a0fe45b249898854994daff64c86b8918bb177144392a6ad7')
pin(OLD/'verify.py','db81906460f00f2697caf722df7152f25b2ae22837238a9b209ce4d8704575a7')
pin(ROOT/'all_words.cu','a38379365e0f4efa027d8a34795b4de5fef2f7d7fa47e862843314b07a740778')
CHECKER=pin(ROOT/'all_words.cubin','181a1e3d2902e2ff1106ff926219beb20506dbe438b5b81104858cd16d134ed6')
for v in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[v]='1'
sys.path.insert(0,str(OLD))
import screen_once as old
import verify
import operands as op
from operands import np
LIST=old.filtered()
BASE=dict(integer='base160',sparse='rows4')
# The last two seeds have no involvement in choosing a candidate.
SEEDS=(800171,900499,542031,618437,193649)
def images(kind):
    return {n:pin(OLD/'bin'/(n+'.cubin'),old.model['eligible'][n]) for n in LIST[kind]}
def size(kind,seed):
    need(kind in LIST and seed in SEEDS,'test')
    if seed==SEEDS[0]:return (2,384 if kind=='integer' else 17)
    return (170,65536) if kind=='integer' else (1020,1024)
def geometry(kind,seed):
    z,k=size(kind,seed)
    facts={old.specs(n,z,k)[1:] for n in LIST[kind]}
    need(len(facts)==1,'different work')
    ops,step=facts.pop()
    if z>2:
        need(ops==(10952166604800 if kind=='integer' else 4380866641920),'operations')
    return dict(z=z,k=k,ops=ops,bytes=z*step,words=z*step//4)
def dense(seed,z,k):
    a,b,t=op.basis(seed,z,k,z==2)
    packed=[op.strips(a),op.strips(b),t]
    # Reconstruct source rows from the actual 16-row strips, not the logical fixture.
    for target,actual in zip((a,b),packed[:2]):
        need(np.array_equal(actual.swapaxes(2,3).reshape(target.shape),target),'basis order')
    out=np.empty((z,640,768),'<i4')
    for i in range(z):
        y=op.matrix_ref(a[i],b[i],t[i])
        # Independent direct, expanded K terms. Every output for controls, three distinct
        # coordinates per full matrix. matrix_ref itself computes all values exactly.
        u,v,r,s=t[i].T
        if z==2:
            x1=64.+a[i][:,u]-a[i][:,v]
            x2=64.+b[i][:,r]-b[i][:,s]
            need(np.array_equal(x1@x2.T,y),'expanded integer control')
        else:
            for row,col in [(0,0),(639,767),((i*173+7)%640,(i*61+29)%768)]:
                pa=a[i,row].astype(np.int64);pb=b[i,col].astype(np.int64)
                need(int((64+pa[u]-pa[v])@(64+pb[r]-pb[s]))==int(y[row,col]),'expanded integer')
        out[i]=y
    return packed,out
def sparse(seed,z,k):
    tiles=np.empty((z,2,16,32,4),'<u4')
    desc=np.empty((z,2,10),'<u4')
    target=np.empty((z,128,64),'<f4')
    for start in range(0,z,24):
        n=min(z-start,24)
        payload=op.sparse(seed+start,n)
        tt,dd=op.encode_fp(payload)
        ref=op.fp_ref(payload,k)
        for i,(tile,d) in enumerate(zip(tt,dd)):
            a,b=verify.decode_fp(tile,d)
            reconstructed=sum(a[q].reshape(128,128)@b[q].reshape(64,128).T for q in range(2))*k
            need(np.array_equal(reconstructed,ref[i]),'FP4 pairwise decoding and scaling')
        tiles[start:start+n]=tt
        desc[start:start+n]=dd
        target[start:start+n]=ref
    return [tiles,desc],target
def dataset(kind,seed):
    geo=geometry(kind,seed);z,k=geo['z'],geo['k']
    arrays,y=(dense if kind=='integer' else sparse)(seed,z,k)
    need(y.nbytes==geo['bytes'] and all(x.flags.c_contiguous for x in [*arrays,y]),'size/strides')
    need(np.isfinite(y).all() and not np.any(y.view('<u4')==0xffffffff),'poison or nonfinite')
    hashes=[sha(memoryview(x)) for x in y]
    need(len(set(hashes))==z,'duplicate output')
    rec=dict(**geo,seed=seed,kind=kind,expected=sha(memoryview(y)),parts=sha(''.join(hashes).encode()),
            input=[sha(memoryview(x)) for x in arrays])
    if seed in SEEDS[1:3]:
        need(rec['parts'].startswith({'integer':['63147faee410ca09','e5f8a5f882593981'],
              'sparse':['1de75ce6282ea2b1','8341cbe4b82e6e20']}[kind][SEEDS.index(seed)-1]),'archived value')
    return arrays,y,rec
def blocks(words):
    need(words%4==0,'uint4')
    return min(680,words//(256*4))
def coverage():
    for kind in LIST:
        for seed in SEEDS[:2]:
            e=geometry(kind,seed)['words']
            lanes=blocks(e)*256
            n=e//4
            q,r=divmod(n,lanes)
            need(q>=1 and q*lanes+r==n and n<2**31,'coverage')
            need(sum((n-1-j)//lanes+1 for j in range(lanes))==n,'omitted')
            for fault in (0,3,e//2,e-1):
                word=fault//4
                need((word%lanes)+(word//lanes)*lanes==word,'incomplete assignment')
def generate():
    coverage()
    info=dict(stage='CPU references only',source=sha(Path(__file__).read_bytes()),checker=sha(CHECKER),
              cases={},images={})
    for kind in LIST:
        info['images'][kind]={k:sha(v) for k,v in images(kind).items()}
        for seed in SEEDS:
            arrays,y,rec=dataset(kind,seed)
            info['cases'][kind+str(seed)]=rec
            del arrays,y
    return info
if __name__=='__main__':
    print(json.dumps(generate(),indent=2))

