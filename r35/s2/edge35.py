"""K780 last-row fixtures. No CUDA or control imports. All coordinates are zero-based."""
import hashlib, os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[k]='1'
import numpy as np
from functools import lru_cache
W='<u4'
U=np.uint32
K=65536
SENT=0xa5a5a5a5
def need(ok,msg):
    if not ok: raise ValueError(msg)
def digest(x):
    return hashlib.sha256(memoryview(np.ascontiguousarray(x)).cast('B')).hexdigest()
def pack(v):
    return (v.astype('i2')+32).astype('u1').reshape(-1,16,128).transpose(0,2,1).copy()
def mask(v):
    need(v.shape==(64,) and v.dtype==np.uint8 and v.max()<=1,'0/1 corrections only')
    return v.reshape(2,2,4,4).transpose(0,2,1,3).copy().view(W).reshape(16)
def unmask(v):
    return np.array([(int(v[(i//32)*8+(i%16//4)*2+(i//16)%2])>>(8*(i%4)))&255
                     for i in range(64)],dtype='u1')
def fields():
    # 0 = off, 1 = all 64 bytes set, 2..65 = isolated one-hot challenges.
    return np.concatenate((np.zeros((1,64),'u1'),np.ones((1,64),'u1'),np.eye(64,dtype='u1')))
def rol(x):
    return (x<<13)|(x>>19)
@lru_cache(maxsize=1)
def output_map():
    # Raw v[j, i, h, tid] written at s=2047. Reorder B pairs and the own-A fragment.
    j,i,h,t=np.indices((8,5,4,256))
    wr=t//128; wc=(t//32)%4
    ai=np.where(i==0,wc,np.where(i<=wc,i-1,i))
    row=80*wr+16*ai+(t%32)//4+(h//2)*8
    col=64*wc+8*(j^(wr*4))+2*(t%4)+h%2
    idx=(row*256+col).ravel()
    need(np.array_equal(np.sort(idx),np.arange(40960)),'missing/duplicate coordinate')
    # Independent reconstruction from the aoff[] and boff[] SMEM read sequences.
    for warp in range(8):
        r,w=divmod(warp,4)
        ar=[w]+[x for x in range(5) if x!=w]
        bc=([0,1,2,3] if not r else [2,3,0,1])
        for l in range(32):
            mat=(np.arange(160*256).reshape(160,256)[80*r:80*r+80,64*w:64*w+64]
                 .reshape(5,2,8,4,2,4,2)[ar,:,l//4,:,:,:,:])
            want=mat[:,:,bc,:,:,:][:,:,:,:,l%4,:].transpose(2,3,0,1,4).ravel()
            need(np.array_equal(want,idx[32*warp+l::256]),'register map')
    return idx
def raw_inputs(seed):
    rng=np.random.default_rng(seed)
    a=rng.integers(-32,32,(32800,128),dtype='i1')
    # Explicit storage rows beyond the logical matrix. Their trace is diagnostic only.
    a[32768:]=0
    b=rng.integers(-32,32,(256,128),dtype='i1')
    ix=rng.integers(0,128,(K,2,2),dtype=W)
    hit=ix[:,:,0]==ix[:,:,1]
    ix[:,:,1][hit]=(ix[:,:,1][hit]+11)%128
    ps=((ix[:,:,0]<<4)|(ix[:,:,1]<<20)).copy()
    return a,b,ix,ps
def tile_gold(a,b,ix,target,f):
    # Each partial matrix product is exact in binary64, folded as unsigned words.
    a=a.astype('i2');b=b.astype('i2')
    acc=np.zeros((160,256),W)
    trace=np.zeros((16,256),W)
    alt=np.zeros((len(f),16,4,4),W)
    # A row defect contributes the same signed amount to every later prefix.
    j=ix[:64,1]
    right=64+b[:,j[:,0]]-b[:,j[:,1]]
    offset=(f.astype('i4')@right.T.astype('i4')).astype(W)
    for step,t in enumerate(ix.reshape(-1,128,2,2)):
        u=64+a[:,t[:,0,0]]-a[:,t[:,0,1]]
        v=64+b[:,t[:,1,0]]-b[:,t[:,1,1]]
        acc+=(u.astype('f8')@v.astype('f8').T).astype(W)
        lane=acc.reshape(2,5,2,8,4,8,4,2).transpose(0,4,3,6,1,2,5,7).reshape(256,160)
        r=step%16
        trace[r]=rol(trace[r])^np.bitwise_xor.reduce(lane,axis=1)
        diff=(acc[target]^(acc[target]-offset)).reshape(len(f),4,8,4,2)
        alt[:,r]=rol(alt[:,r])^np.bitwise_xor.reduce(np.bitwise_xor.reduce(diff,axis=4),axis=2)
    words=acc[target]-offset
    alltr=np.broadcast_to(trace,(len(f),16,256)).copy()
    tid=(target//80)*128+(target%8)*4
    for col in range(4):
        alltr[:,:,tid+col*32:tid+col*32+4]^=alt[:,:,col]
    return acc,words,alltr
def packed_crosscheck(pa,pb,ps,target,want,trace,f):
    # Reconstruct *only* the affected row from packed addresses. Inject corr in the
    # two K32 reconstruction stages themselves, rather than subtracting from products.
    aa=pa[target//16,:,target%16].astype('i4')
    bb=pb.transpose(0,2,1).reshape(256,128).astype('i4')
    base=64+aa[(ps[:,0]&65535)//16]-aa[ps[:,0]>>20]
    corr=np.stack([mask(g) for g in f])
    lhs=np.broadcast_to(base[:128].astype('u1'),(len(f),128)).copy()
    col=np.arange(16).reshape(2,2,4).transpose(0,2,1).ravel()
    w=lhs.view(W)
    w[:,col]-=corr
    need(np.array_equal(lhs[:,:64],base[:64]-f),'post-index byte order')
    prefix=np.zeros((len(f),256),W);diff=np.zeros((len(f),16,4,4),W)
    for step,t in enumerate(ps.reshape(-1,128,2)):
        rhs=64+bb[:,(t[:,1]&65535)//16]-bb[:,t[:,1]>>20]
        if step==0:prefix+=(lhs.astype('i4')@rhs.T).astype(W)
        else:prefix+=(base[128*step:128*(step+1)]@rhs.T).astype(W)
        u=(prefix^prefix[:1]).reshape(len(f),4,8,4,2)
        fold=np.bitwise_xor.reduce(u.transpose(0,1,3,2,4).reshape(len(f),4,4,16),axis=-1)
        shift=(13*((511-step)//16))%32
        diff[:,step%16]^=(fold<<shift)|(fold>>((32-shift)%32))
    need(np.array_equal(prefix,want),'packed terminal matrix')
    exp=np.zeros_like(trace)
    for g in range(4):
        start=(target//80)*128+(target%8)*4+32*g
        exp[:,:,start:start+4]=diff[:,:,g]
    need(np.array_equal(trace^trace[:1],exp),'packed terminal trace')
def fixtures(seed=350447,verify=True):
    a,b,ix,ps=raw_inputs(seed)
    pa,pb=pack(a),pack(b)
    allf=fields();perm=output_map()
    need(all(np.array_equal(unmask(mask(f)),f) for f in allf),'mask encoding')
    for row in (67,203,204):
        target=159 if row!=204 else 127
        f=allf if row in (67,204) else allf[:2]
        acc,words,tr=tile_gold(a[160*row:160*(row+1)],b,ix,target,f)
        if verify:
            packed_crosscheck(pa[row*10:row*10+10],pb,ps,target,words,tr,f)
            need(len(set(map(digest,tr)))==len(f),'invisible byte in trace')
            need(len(set(map(digest,words)))==len(f),'invisible byte in matrix')
        def case(tag,m,case_id,active,skip=False):
            diag=tag=='edge2047'
            need((not diag and m//160>row) or (m==32768 and row==204 and (skip or diag)),'tile bound')
            need(not diag or (not skip and row==204 and m==32768),'edge guard')
            need(active==(not skip and (m//16-1)==row*10+target//16),'logical predicate')
            length=(row+1)*4096+40960*int(diag)
            out=np.full(length,0xa5a5a5a5,W)
            idx=case_id if active else 0
            if not skip:out[row*4096:(row+1)*4096]=tr[idx].ravel()
            if diag:
                matrix=acc.copy();matrix[target]=words[idx]
                out[-40960:]=matrix.ravel()[perm]
            inp=(pa,pb,ps,mask(f[case_id]))
            meta=dict(kind='k',grid=[1,1],m=m,n=256,k=K,lo=row,hi=row+1,
                      inputs=list(map(digest,inp)),outputs=[(out.nbytes,digest(out))])
            label=dict(tag=tag,case_id=case_id,cta_row=row,m=m,trigger_fragment=m//16-1,
                       touched_fragment=(m//16-1 if active and case_id else None),
                       untouched=skip,trace_words=0 if skip else 4096,matrix_words=40960*int(diag),
                       verified_with_sentinel_words=length,correction_sha256=meta['inputs'][-1])
            return label,(inp,meta),out
        if row!=204:
            # Same input, same CTA coordinate. Local end and global end differ.
            for m,active in ((32768,False),((row+1)*160,True)):
                for k in (0,1):yield case('w40',m,k,active)
            if row==67:
                for k in range(2,66):
                    yield case('w40',32768,k,False)
                    yield case('w40',10880,k,True)
        else:
            yield case('w40',32768,1,False,True)
            for k in range(66):yield case('edge2047',32768,k,True)
def test():
    rows=[]
    for label,(_,m),_ in fixtures():
        rows.append(dict(**label,output=m['outputs'][0][1]))
    need(len(rows)==203,'case count')
    for i in (0,132):
        need(rows[i]['output']==rows[i+1]['output']==rows[i+2]['output']!=rows[i+3]['output'],'boundary polarity')
    need(all(rows[i]['output']==rows[0]['output']!=rows[i+1]['output'] for i in range(4,132,2)),'row 67 false end')
    need(len({rows[i]['output'] for i in range(5,132,2)})==64,'row 67 one-hot')
    need(rows[136]['untouched'] and len(set(x['output'] for x in rows[137:]))==66,'tail identities')
    return dict(source='CPU',device_tested=False,one_hot=64,one_hot_groups=3,full_k=K,rows=rows)
if __name__=='__main__':
    import json
    print(json.dumps(test(),indent=2))
