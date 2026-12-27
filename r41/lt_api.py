"""ctypes bindings for the documented Windows cuSPARSELt 0.10.0 API."""
from pathlib import Path
import os,ctypes as c,hashlib,sys
from contextlib import ExitStack
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from fixture import check
P=c.c_void_p
I=c.c_int32
Z=c.c_size_t
L=c.c_int64
F=c.c_float
ref=c.byref
FP4=33
FP32=0
F32_COMPUTE=2
COL,ROW=1,2
NORMAL,TRANSPOSE=0,1
VEC32_UE4M3=2
SCALE_A,SCALE_B=10,11
SCALE_A_PTR,SCALE_B_PTR=15,16
CFG,COUNT=0,1
LT='cusparseLt_13.dll'
PIN='77b6dbbca40530e62ef776e09aba81319d22d74503a5f392136a3294a9b74361'
NV='d9adefe6df8a585ddbfabeab4a3a374d7601faf32d31316df933be71bcb14240'
def file_sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
class Failure(RuntimeError):
    def __init__(self,op,code):
        self.op=op;self.code=code
        super().__init__(op+' returned '+str(code))
def aligned():
    backing=c.create_string_buffer(527)
    addr=(c.addressof(backing)+15)&~15
    ptr=P(addr);ptr.storage=backing
    check(addr%16==0 and addr+512<=c.addressof(backing)+len(backing),'opaque handle')
    return ptr
class Library:
    functions={
        'Init':[P],'Destroy':[P],'GetVersion':[P,P],'GetProperty':[I,P],
        'DenseDescriptorInit':[P,P,L,L,L,c.c_uint32,I,I],
        'StructuredDescriptorInit':[P,P,L,L,L,c.c_uint32,I,I,I],
        'MatDescriptorDestroy':[P],
        'MatmulDescriptorInit':[P,P,I,I,P,P,P,P,I],
        'MatmulDescSetAttribute':[P,P,I,P,Z],
        'MatmulAlgSelectionInit':[P,P,P,I],'MatmulAlgSelectionDestroy':[P],
        'MatmulAlgGetAttribute':[P,P,I,P,Z],'MatmulAlgSetAttribute':[P,P,I,P,Z],
        'MatmulPlanInit':[P,P,P,P],'MatmulPlanDestroy':[P],
        'MatmulGetWorkspace':[P,P,P],
        'SpMMAPruneCheck':[P,P,P,P,P],
        'SpMMACompressedSize':[P,P,P,P],'SpMMACompress':[P,P,P,P,P,P],
        'Matmul':[P,P,P,P,P,P,P,P,P,P,I]}
    def __init__(self,es,dll,nv):
        check(os.name=='nt' and c.sizeof(P)==8 and sys.flags.isolated and
            sys.dont_write_bytecode,'Windows x64 Python -I -B')
        check(dll.name==LT and file_sha(dll)==PIN and file_sha(nv)==NV,'pinned libraries')
        es.enter_context(os.add_dll_directory(str(nv.resolve().parent)))
        es.enter_context(os.add_dll_directory(str(dll.resolve().parent)))
        self.lib=c.WinDLL(str(dll.resolve()))
        self.api={}
        for k,args in self.functions.items():
            f=getattr(self.lib,'cusparseLt'+k)
            f.restype=I;f.argtypes=args
            self.api[k]=f
    def call(self,key,*args):
        check(key in self.api and len(args)==len(self.functions[key]),'prototype '+key)
        status=self.api[key](*args)
        if status:raise Failure(key,status)
    def init(self,es):
        self.h=aligned()
        self.call('Init',self.h)
        es.callback(self.call,'Destroy',self.h)
        v=I()
        self.call('GetVersion',self.h,ref(v))
        check(v.value==1000,'library version')
        return v.value
    def attribute(self,mm,key,arg):
        self.call('MatmulDescSetAttribute',self.h,mm,key,ref(arg),c.sizeof(arg))
    def new(self,es,m,n,k,layout,sa,sb):
        def matrix(r,col,ld,order,typ,compressed=False):
            ptr=aligned()
            key='StructuredDescriptorInit' if compressed else 'DenseDescriptorInit'
            self.call(key,self.h,ptr,r,col,ld,16,typ,order,*([0] if compressed else []))
            es.callback(self.call,'MatDescriptorDestroy',ptr)
            return ptr
        check(layout in ['NT-R','TN-C','NN-R','NT-C','TN-R','NN-C'],'layout')
        la,lb=layout[:2]
        out_order=ROW if layout[-1]=='R' else COL
        # Same contiguous K elements. Describe the stored transpose explicitly.
        A=matrix(m,k,k,ROW,FP4,True) if la=='N' else matrix(k,m,k,COL,FP4,True)
        B=matrix(k,n,k,COL,FP4) if lb=='N' else matrix(n,k,k,ROW,FP4)
        Cmat=matrix(m,n,n if out_order==ROW else m,out_order,FP32)
        Dmat=matrix(m,n,n if out_order==ROW else m,out_order,FP32)
        mm=aligned()
        self.call('MatmulDescriptorInit',self.h,mm,int(la=='T'),int(lb=='T'),A,B,Cmat,Dmat,F32_COMPUTE)
        # No MatmulSearch, so the optional sparse matrix pointer is not used.
        # The exact numerical controls exercise A and B scaling independently.
        self.attribute(mm,SCALE_A,I(VEC32_UE4M3))
        self.attribute(mm,SCALE_B,I(VEC32_UE4M3))
        self.attribute(mm,SCALE_A_PTR,P(sa))
        self.attribute(mm,SCALE_B_PTR,P(sb))
        return mm
    def get(self,alg,key):
        value=I()
        self.call('MatmulAlgGetAttribute',self.h,alg,key,ref(value),c.sizeof(value))
        return value.value
    def algorithm(self,es,mm,cfg=None):
        alg=aligned()
        self.call('MatmulAlgSelectionInit',self.h,alg,mm,0)
        es.callback(self.call,'MatmulAlgSelectionDestroy',alg)
        n=self.get(alg,COUNT)
        check(0<n<=8192,'algorithm count')
        if cfg is not None:
            check(0<=cfg<n,'index')
            flag=I(cfg)
            self.call('MatmulAlgSetAttribute',self.h,alg,CFG,ref(flag),c.sizeof(flag))
        current=self.get(alg,CFG)
        check(0<=current<n and (cfg is None or current==cfg),'selected algorithm')
        plan=aligned()
        self.call('MatmulPlanInit',self.h,plan,mm,alg)
        es.callback(self.call,'MatmulPlanDestroy',plan)
        work,compressed,tmp=Z(),Z(),Z()
        self.call('MatmulGetWorkspace',self.h,plan,ref(work))
        self.call('SpMMACompressedSize',self.h,plan,ref(compressed),ref(tmp))
        return plan,dict(index=current,count=n,workspace=work.value,packed=compressed.value,scratch=tmp.value)
if __name__=='__main__':
    with ExitStack() as stack:
        lib=Library(stack,Path(sys.argv[1]),Path(sys.argv[2]))
        print('Verified library fingerprint and',len(lib.api),'exported entry points. No GPU calls.')
