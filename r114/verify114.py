"""Reset and validate every prefix byte before a slot is eligible for reuse."""
from pathlib import Path
import ctypes as c,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import alphabet114 as a
from alphabet114 import need,sha,t,PAD,TOKEN
FROZEN='e7588ada689c0153e5a6f6eb77fccb8f89c17f8757cca18fa674d4e77c42629a'
SOURCE='ae2ce5a972353364fc012b49a1593a2ae7da4198764ea35db9d08f0dfb511f65'
def initialize(v,m):
    need(v.flags.c_contiguous and v.flags.writeable and v.ndim==1 and v.dtype.name=='uint8' and
         v.ctypes.data%16==0 and len(v)==t.size(m)+2*PAD,'page')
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
        need(sha((a.HERE/'consume114.c').read_bytes())==SOURCE,'checker source')
        self.lib=c.CDLL(str(path.resolve(strict=True)))
        self.fn=self.lib.consume114
        u=c.c_uint32;v=c.c_void_p;b=c.c_size_t
        self.fn.argtypes=[v,b,v,b,u,u,u];self.fn.restype=u
        a.validate()
    def consume(self,page,final,m,rot,guard):
        need(type(rot) is int and 0<=rot<30 and type(guard) is int and guard in (0x96,0x69),'index')
        need(final.ndim==1 and final.flags.c_contiguous and final.dtype.str in ('<u4','<f4') and
           len(final)==t.P*t.WORDS and page.ndim==1 and page.dtype.str=='|u1' and page.flags.c_contiguous and
           page.flags.writeable and len(page)==t.size(m)+2*PAD,'layout')
        need(self.fn(page.ctypes.data,page.nbytes,final.ctypes.data,len(final),m,rot,guard)==1,'prefix bytes or guards')
def verify_numpy(page,final,m,rot,guard):
    import numpy as np
    need(len(page)==t.size(m)+2*PAD and page.ndim==1,'page size')
    need((page[:PAD]==0xa5).all() and (page[-PAD:]==0x5a).all(),'host markers')
    view=page[PAD:-PAD]
    y=final.reshape(30,-1).view('<f4')
    for step,src,dst,n in t.schedule(m,rot):
        received=view[dst:dst+n]
        if n==PAD:need((received==guard).all(),'guard')
        else:
            x=y[(src-PAD)//t.UNIT]*np.float32(t.prefix(step)/4096)
            need(np.array_equal(x.view('u1'),received),'prefix')
        received.fill(TOKEN)
