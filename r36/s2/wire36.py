"""K64 ABI cross-check. No imports from the reference encoder or decoder."""
import hashlib,json,os
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[name]='1'
import numpy as np
ABI='S2.R36.E2M1.K128x8.K64bits2to5.v1'
def require(ok,what):
    if not ok:raise ValueError(what)
def sha(v):
    return hashlib.sha256(memoryview(np.ascontiguousarray(v)).cast('B')).hexdigest()
def bind(rec):
    return hashlib.sha256(json.dumps(rec,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')).hexdigest()
def check_cross(mat,desc):
    """Index original K128 four-bit registers and compare the actual bytes to
    every K64 operand. This does not use encode(), decode() or a round trip.
    Contract is the single-panel, uniform-per-fragment metadata used in q36.
    """
    require(mat.shape==(510,3,16,32,4) and mat.dtype=='<u4' and mat.flags.c_contiguous,'panel buffer')
    require(desc.shape==(510,9) and desc.dtype=='<u4' and desc.flags.c_contiguous,'descriptor buffer')
    # Independent list of six lawful ordered pairs, repeated across each u32.
    words={k*0x11111111 for k in (4,8,12,9,13,14)}
    require(set(map(int,np.unique(desc[:,:8])))==words,'ordered position pairs')
    require(np.isin(desc[:,8],[0x7e7e7e7e,0x7f7f7f7f]).all(),'scale broadcast')
    require(not (mat[:,1:] & 0xc3c3c3c3).any(),'K64 forbidden padding bits')
    for left in (True,False):
        # All rows and all compressed columns. A K64 has 32 nonzeros per row.
        # B is column major. Each uncompressed B column has 64 codes per half.
        r,k=np.indices((128,32) if left else (64,64))
        if left:
            group=r//16
            lane64=4*(r%8)+(k%16)//4
            word64=2*(k//16)+(r%16)//8
        else:
            group=8+r//8
            lane64=4*(r%8)+(k%16)//4
            word64=k//16
        for half in (0,1):
            if left:
                # Two selected pairs (ab,cd) from each eight -> (ac,bd).
                u=half*32+4*(k//4)+2*(k%2)+(k//2)%2
                word128=2*(u//32)+(r%16)//8
            else:
                # B uses even K positions first in each eight, then the odds.
                u=half*64+8*(k//8)+2*(k%4)+(k//4)%2
                word128=u//32
            lane128=4*(r%8)+(u%32)//8
            for start in range(0,510,30):
                slab=mat[start:start+30]
                original=(slab[:,0,group,lane128,word128]>>(4*(u%8)))&15
                current=(slab[:,half+1,group,lane64,word64]>>(8*(k%4)))&255
                require(np.array_equal(current,original*4),'K128/K64 byte mismatch')
    return True
def describe(mat,desc,gold,n):
    payload=dict(abi=ABI,rounds=n,grid=[510,1,1],threads=128,
        inputs=[sha(mat),sha(desc)],planes=[sha(mat[:,i]) for i in range(3)],
        output=sha(gold),shape=[list(x.shape) for x in (mat,desc,gold)],
        types=[x.dtype.str for x in (mat,desc,gold)],
        bytes=[int(x.nbytes) for x in (mat,desc,gold)])
    return dict(payload,binding_sha256=bind(payload))
def verify_record(rec,inputs,expected,n):
    payload={k:v for k,v in rec.items() if k!='binding_sha256'}
    require(rec['binding_sha256']==bind(payload),'binding digest')
    require(payload['abi']==ABI and type(n) is int and n in (1,32768) and payload['rounds']==n,'ABI or length')
    require(payload['inputs']==inputs and payload['output']==expected,'hash mix-up')
    require(payload['grid']==[510,1,1] and payload['threads']==128 and
        payload['shape']==[[510,3,16,32,4],[510,9],[510,128,64]] and
        payload['types']==['<u4','<u4','<f4'] and payload['bytes']==[12533760,18360,16711680],
        'geometry')
    require(len(payload['planes'])==len(set(payload['planes']))==3,'lost K half')
    return True
