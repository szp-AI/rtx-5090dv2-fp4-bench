"""Bounded alternating one and two strips. Validate and restore before reusing a slot."""
from pathlib import Path
import sys,ctypes as c
sys.path.insert(0,str(Path(__file__).resolve().parent))
from reads128 import need,sha,HERE,PAGE,PAD,UNIT,B,size,marker,offsets,core
import alphabet114 as a
TOKEN=a.TOKEN
FROZEN='9ed99e79cea7a9a5601bd955127c5a37b499190bd57f303ae29b8008f58b4dc8'
SOURCE='bbe170745644f72e97e64b834fac4e29efa6a77a805d6410ff9db0426fb68f4c'
def initialize(v):
    need(v.flags.c_contiguous and v.flags.writeable and v.ndim==1 and v.dtype.name=='uint8' and
         v.ctypes.data%16==0 and len(v)==PAGE,'page')
    v[:PAD].fill(0xa5)
    v[PAD:-PAD].fill(TOKEN)
    v[-PAD:].fill(0x5a)
def preamble(v):
    return (v[:PAD]==0xa5).all() and (v[-PAD:]==0x5a).all() and (v[PAD:-PAD]==TOKEN).all()
class Consumer:
    def __init__(self,path,expected=FROZEN):
        from numpy._core._multiarray_umath import __cpu_features__ as features
        need(sys.byteorder=='little' and c.sizeof(c.c_void_p)==8 and features['AVX512F'],'AVX-512F x64')
        path=Path(path)
        need(path.is_file() and not path.is_symlink() and sha(path.read_bytes())==expected,'checker build')
        need(sha((HERE/'consume128.c').read_bytes())==SOURCE,'checker source')
        self.lib=c.CDLL(str(path.resolve(strict=True)))
        self.fn=self.lib.consume128
        u=c.c_uint32;v=c.c_void_p;b=c.c_size_t
        self.fn.argtypes=[v,b,v,b,u,u];self.fn.restype=u
        a.validate()
    def consume(self,page,final,job,guard):
        need(type(job) is int and 0<=job<2**31 and type(guard) is int and guard==marker(job),'job')
        need(final.ndim==1 and final.flags.c_contiguous and final.dtype.str in ('<u4','<f4') and
             final.nbytes==B and page.ndim==1 and page.dtype.str=='|u1' and page.flags.c_contiguous and
             page.flags.writeable and len(page)==PAGE,'layout')
        need(self.fn(page.ctypes.data,page.nbytes,final.ctypes.data,len(final),job,guard)==1,'prefix bytes or guards')
def consume_numpy(page,final,job,guard):
    import numpy as np
    need(page.ndim==1 and len(page)==PAGE and marker(job)==guard,'page')
    need((page[:PAD]==0xa5).all() and (page[-PAD:]==0x5a).all(),'markers')
    ref=final.view('<f4').reshape(30,-1)
    pos=PAD
    for j in range(30):
        need((page[pos:pos+2*PAD]==guard).all(),'output pads')
        page[pos:pos+2*PAD].fill(TOKEN)
        pos+=2*PAD
        for h in offsets(job):
            v=page[pos:pos+UNIT]
            need(np.array_equal(v,(ref[(h+j)%30]*np.float32(core.prefix(j)/4096)).view('u1')),'values')
            v.fill(TOKEN)
            pos+=UNIT
    need(pos==PAD+size(job) and (page[pos:-PAD]==TOKEN).all(),'tail')
def materialize(page,final,job):
    # CPU only. Source and target are memory objects. No physical DMA is inferred.
    import numpy as np
    from reads128 import bind
    need(preamble(page),'fresh')
    base=2**40;host=page.ctypes.data
    for j,stage in enumerate(bind(job,host,base)):
        for dst,src,length in stage:
            i=dst.value-host
            n=length.value
            if n==PAD:page[i:i+n].fill(marker(job))
            else:
                k=(src.value-base-PAD)//4
                view=page[i:i+n].view('<f4')
                np.multiply(final.view('<f4')[k:k+len(view)],np.float32(((j+1)*4096//31)/4096),out=view)
    need(not (page[PAD:PAD+size(job)]==TOKEN).any(),'reserved byte hit')
