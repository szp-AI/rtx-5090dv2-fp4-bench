"""Local synthetic FP4 test buffers. No GPU, pools, clock or power controls."""
from pathlib import Path
import ctypes as c, hashlib, os, sys, random, time, json, struct
for k in ['MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS']:
    os.environ[k]='1'
import numpy as np
root=Path(__file__).resolve().parent
M,WORDS=510,4177920
L,I,B=86080,12552120,16711680
PERIOD=20889600
def check(valid,msg):
    if not valid:raise ValueError(msg)
def sha(buffer):return hashlib.sha256(buffer).hexdigest()
def weights(seed):
    r=random.Random(seed)
    w=np.array([r.choices([-2,-1,1,2],k=64) for _ in range(2)],dtype='<i4')
    for row in w:
        if np.count_nonzero(abs(row)==2)%2==0:row[-1]=1 if abs(row[-1])==2 else -2
    return w
class Slot:
    def __init__(self):
        self.data=np.empty(I//4,'<u4')
        self.test=np.empty(WORDS,'<u4')
        self.ref=np.empty(WORDS,'<u4')
        self.a,self.b,self.r=[x.ctypes.data for x in [self.data,self.test,self.ref]]
        self.views=[memoryview(x).cast('B').toreadonly() for x in (self.data,self.test,self.ref)]
        check(self.a!=self.b and self.a!=self.r and self.b!=self.r and
              list(map(len,self.views))==[I,B,B],'buffers')
    def planes(self):
        return self.data[:-9*M].reshape(M,3,16,32,4),self.data[-9*M:].reshape(M,9)
class Engine:
    def __init__(self,nonce,w):
        check(sys.byteorder=='little' and 0<=nonce<1<<26,'platform')
        from numpy._core._multiarray_umath import __cpu_features__ as features
        check(all(features[k] for k in ['AVX2','POPCNT','BMI2','AVX512F','AVX512VPOPCNTDQ']),'znver4 features')
        u,p=c.c_uint32,c.c_void_p
        self.lib=c.CDLL(str(root/'host.dll'))
        for name,types in [('table_bytes',[]),('prepare',[p,u,p]),('reference',[p,u,p]),
                           ('encode',[p,u,p]),('emulate',[p,p]),('compare',[p,p])]:
            f=getattr(self.lib,name)
            f.argtypes=types;f.restype=u
        n=self.lib.table_bytes()
        check(10000<n<200000 and w.shape==(2,64) and w.dtype==np.dtype('<i4') and
              w.flags.c_contiguous and np.isin(w,[-2,-1,1,2]).all(),'weights')
        self.table=c.create_string_buffer(n)
        self.nonce=nonce
        self.w=w.copy()
        check(self.lib.prepare(self.table,nonce,self.w.ctypes.data)==1,'table')
    def encode(self,id,s):check(0<=id<L and self.lib.encode(self.table,id,s.a)==1,'encode')
    def emulate(self,s):check(self.lib.emulate(s.a,s.b)==1,'input decoding')
    def reference(self,id,s):check(0<=id<L and self.lib.reference(self.table,id,s.r)==1,'oracle')
    def compare(self,s):check(self.lib.compare(s.b,s.r)==1,'compare')
def negative(engine,s):
    engine.encode(1,s);engine.reference(1,s)
    engine.emulate(s);engine.compare(s)
    for a,k,bit in [(s.data,0,0),(s.data,2048,1),(s.data,4096,7),
                    (s.data,4097,2),(s.data,-1,1),(s.data,-9,4),
                    (s.test,0,31),(s.ref,-1,1),(s.test,-1,0),
                    (s.ref,WORDS//2,7)]:
        a[k]^=1<<bit
        try:
            if a is s.data:engine.emulate(s)
            engine.compare(s)
        except ValueError:pass
        else:raise AssertionError('negative')
        finally:a[k]^=1<<bit
        engine.emulate(s);engine.compare(s)
    engine.reference(2,s)
    check(not engine.lib.compare(s.b,s.r),'stale')
    check(engine.lib.reference(engine.table,L,s.r)==0 and engine.lib.encode(engine.table,L,s.a)==0,'range')
    engine.reference(1,s);engine.compare(s)
    return 13
def quick():
    s=Slot();e=Engine(35722001,weights(2032701))
    print('Control checks',negative(e,s))
    timings=[]
    for i in (0,1,17,8000,86079):
        a=time.perf_counter_ns();e.encode(i,s);b=time.perf_counter_ns()
        e.emulate(s);c0=time.perf_counter_ns()
        e.reference(i,s);d=time.perf_counter_ns()
        e.compare(s);f=time.perf_counter_ns()
        q=sha(s.test)
        g=time.perf_counter_ns()
        check(q==sha(s.ref) and np.array_equal(s.test,s.ref) and np.isfinite(s.test.view('f4')).all(),'CPU')
        timings.append((b-a,c0-b,d-c0,f-d,g-f))
    print('Median ms (pack, decode+dot, transform, compare, SHA)',np.median(timings,axis=0)/1e6)
if __name__=='__main__':quick()
