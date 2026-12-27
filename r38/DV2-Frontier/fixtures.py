"""Equal data, independent host mathematics, explicit register-layout tests."""
from pathlib import Path
import sys,hashlib,os,json
HERE=Path(__file__).resolve().parent
def need(v,why):
    if not v: raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def file(p):return digest(p.read_bytes())
D=HERE.parent/'DV2-Next'
need(file(D/'prepare.py')=='d89137cf5c61a65427b8a4c7496c051ae1e2a945562287d28c2283bfb9421116','helper')
need(file(D/'operands.py')=='14b1c75be8ab3c697132255951a65def94382eb9d7a4d79ef986e3af55916f34','operands')
need(file(D/'verify.py')=='db81906460f00f2697caf722df7152f25b2ae22837238a9b209ce4d8704575a7','decode')
need(file(HERE/'images.json')=='92e6ef2a1a7afb466ee2238d12653c776ae80f79c9a91341799c0dc7f00fdcbd','manifest')
sys.path.insert(0,str(D))
import operands as old
from operands import np
from verify import decode_fp
INFO=json.loads((HERE/'images.json').read_text())
need(file(HERE/'locality.cu')==INFO['source'],'kernel')
SPLITS=(1,2,4,8)
SETS=(748731,297208)
N=340
WARPS=N*4
def program(kind):
    need(kind in ('fp4','int8'),'kind')
    r=INFO['records'][kind]
    b=(HERE/(kind+'.cubin')).read_bytes()
    need(digest(b)==r['cubin_sha256'] and r['rebuild'] and
         r['opsites']['OMMA' if kind=='fp4' else 'IMMA']==32,'compiled image')
    return b
def geometry(blocks,kind,segs):
    need(blocks in SPLITS and kind in ('fp4','int8') and segs in [1,128],'parameters')
    grid,threads,mem=170*blocks,256//blocks,81920//blocks
    need(threads*grid==43520 and mem*blocks==81920,'CTA totals')
    width=128 if kind=='fp4' else 32
    ops=grid*(threads//32)*segs*64*32*(16*8*width*2)
    need(ops==N*128*64*(2*width)*64*segs*2,'logical count')
    return grid,threads,mem,ops
def int_data(seed):
    gen=np.random.default_rng(seed)
    a=gen.integers(1,64,(N,2,128,32),dtype=np.uint8)
    b=gen.integers(1,64,(N,2,64,32),dtype=np.uint8)
    a[:,:,0,:]=b[:,:,0,:]=63
    # FP4 consumes four B words. INT8 only uses two. Poison both unused registers.
    t=np.full((N,2,16,32,4),0xf5d791e3,'<u4')
    v=a.reshape(N,2,8,2,8,2,4,4).transpose(0,1,2,4,6,5,3,7)
    u=b.reshape(N,2,8,8,2,4,4).transpose(0,1,2,3,5,4,6)
    t[:,:,:8]=np.ascontiguousarray(v).view('<u4').reshape(N,2,8,32,4)
    t[:,:,8:,:,:2]=np.ascontiguousarray(u).view('<u4').reshape(N,2,8,32,2)
    ref=(a.astype(np.int32)@b.astype(np.int32).swapaxes(2,3)).sum(1,dtype=np.int32)
    need(2*32*63*63*8192==int(ref[0,0,0])*8192<2**31,'int bound')
    return t,np.zeros((N,2,10),'<u4'),ref
def fp_data(seed):
    tiles=[];descs=[];outs=[]
    for i in range(0,N,20):
        a,b,mask,sc=old.sparse(seed+i,20)
        for x in (a,b):x[(x&7)==4]-=1
        data=a,b,mask,sc
        v,m=old.encode_fp(data)
        tiles.append(v);descs.append(m);outs.append(old.fp_ref(data,1))
    need(64*3*3*3*8192<2**24,'FP32 exactness')
    return tuple(np.concatenate(group) for group in (tiles,descs,outs))
def unpack_int(tile):
    r,k=np.indices((16,32))
    word=tile[:,:8,(r%8)*4+(k%16)//4,k//16*2+r//8]
    a=(word>>(8*(k%4)))&255
    r,k=np.indices((8,32))
    word=tile[:,8:,r*4+(k%16)//4,k//16]
    b=(word>>(8*(k%4)))&255
    return a,b
def check_packing(kind,t,d,answer):
    for n in range(N):
        a,b=(unpack_int(t[n]) if kind=='int8' else decode_fp(t[n],d[n]))
        # All submitted operands are exactly representable binary numbers.
        operands=[q.reshape(2,-1,q.shape[-1]).astype(np.float64) for q in (a,b)]
        actual=(operands[0]@operands[1].swapaxes(-1,-2)).sum(0)
        need(np.array_equal(actual,answer[n]),'packed reference')
        if n==0:need(not np.array_equal(actual,operands[0][0]@operands[1][0].T),'omitted panel')
def target(single,segs):
    out=single*(64*segs)
    need(out.dtype==single.dtype,'type')
    # Lane 0, D0 of accumulator [0,0] for each warp, increasing cumulative K.
    starts=single[:,::64,::32].reshape(WARPS,1)
    stamp=(starts*(np.arange(segs+1,dtype=single.dtype)*64)).copy(order='C')
    stamp[:,0]=0
    need(np.array_equal(stamp[:,-1],out[:,::64,::32].reshape(-1)),'stamp geometry')
    return out,stamp.view('<u4')
def stores():
    lane,i,j,k=np.indices((32,4,4,4))
    for p in SPLITS:
        blocks,threads,smem,ops=geometry(p,'fp4',128)
        warps=np.arange(blocks)[:,None]*(threads//32)+np.arange(threads//32)
        need(np.array_equal(warps.ravel(),np.arange(WARPS)),'work partition')
        marks=np.zeros((128,64),np.int32)
        for w in range(4):
            r=(w//2)*64+i*16+lane//4+8*(k//2)
            c=(w%2)*32+j*8+2*(lane%4)+k%2
            np.add.at(marks,(r,c),1)
        need(np.all(marks==1),'ownership')
        need(N*128*64==marks.size*warps.size//4,'tile count')
def fixture(kind,seed):
    need(seed in SETS,'seed')
    return fp_data(seed) if kind=='fp4' else int_data(seed)
if __name__=='__main__':
    stores()
    records=[]
    for kind in ('int8','fp4'):
        program(kind)
        for seed in SETS:
            t,d,ans=fixture(kind,seed)
            check_packing(kind,t,d,ans)
            record=dict(kind=kind,seed=seed,tiles=digest(t.tobytes()),desc=digest(d.tobytes()),outputs={})
            for s in (1,128):
                ref,heads=target(ans,s)
                need(len({geometry(p,kind,s)[3] for p in SPLITS})==1,'equal work')
                record['outputs'][str(s)]=[digest(ref.tobytes()),digest(heads.tobytes())]
                need(record['outputs'][str(s)][0]!=digest(ref[::-1].tobytes()),'swapped tiles')
            print(kind,seed,ref.size,geometry(1,kind,128)[3],record['outputs']['128'][0][:16])
            records.append(record)
    destination=HERE/'oracles.json'
    data=dict(cpu_only=True,program=file(Path(__file__)),records=records)
    if destination.exists():need(json.loads(destination.read_text())==data,'CPU oracle mismatch')
    else:
        with destination.open('x') as f:json.dump(data,f,indent=1)

