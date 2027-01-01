"""Caller owns the stream, the measured kernel, the final full compare and all timing.
No device is selected here. A Tape must be used serially, one per output allocation.
"""
from pathlib import Path
import sys,ctypes as c,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from model127 import need,sha,enc,taps,policy,HERE,MAX_JOB,WIDTH,THREADS,STAGES,CACHE,TAGS,PAD,SIZE,check_tickets
P,U,J,I=c.c_void_p,c.c_uint64,c.c_uint32,c.c_int
ref=c.byref
def apart(areas):
    for i,(p,n) in enumerate(areas):
        need(type(p) is int and type(n) is int and n>0 and p%16==0 and 0<p<p+n<2**63,'allocation')
        for q,m in areas[:i]:need(max(q,p)>=min(q+m,p+n),'overlap')
def args(params):
    return (P*len(params))(*(c.addressof(t) for t in params))
def arrange(job,guard,out,cache,tags,source,argv):
    need(type(job) is int and 0<=job<MAX_JOB and type(guard) is int and guard in (0x96,0x69),'tag')
    need(len(source)==2 and len(argv)==STAGES,'source')
    apart([(source[0],510*3*16*32*16),(source[1],510*9*4),
           (out,SIZE+2*PAD),(cache,CACHE+2*PAD),(tags,TAGS+2*PAD)])
    ret=[]
    for j,(params,pp) in enumerate(argv):
        need(len(params)==len(pp)==5 and all(c.sizeof(x)==z for x,z in zip(params,(8,8,8,4,4))) and
             [x.value for x in params]==[*source,out+PAD,*taps.ARGS[j]] and
             list(pp)==[c.addressof(x) for x in params],'unmodified c31')
        row=[U(out),U(cache),U(tags+PAD),J(job),J(j),J(guard*0x01010101)]
        ret.append((row,args(row)))
    return ret
class Tape:
    def __init__(self,stack,cu,alloc,stream,image,out):
        self.cu=cu
        self.stream=stream
        self.out=out.value
        self.next=0
        self.pending=None
        spec=json.loads((HERE/'image127.json').read_bytes())
        need(c.sizeof(P)==8 and enc(spec['plan'])==enc(policy()) and sha(image)==spec['compiler']['cubin_sha256'],'module')
        mod,self.fn=P(),P()
        cu('cuModuleLoadData',ref(mod),c.c_char_p(image))
        stack.callback(cu,'cuModuleUnload',mod)
        cu('cuModuleGetFunction',ref(self.fn),mod,b'verify127')
        count=I()
        cu('cuFuncGetAttribute',ref(count),4,self.fn)
        need(count.value==spec['reg'],'registers')
        cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',ref(count),self.fn,THREADS,U(0))
        self.capacity=count.value
        need(0<self.capacity<=6,'capacity')
        self.cache=alloc(CACHE+2*PAD)
        self.tags=alloc(TAGS+2*PAD)
        self.host=(c.c_ubyte*(TAGS+2*PAD))()
        stack.callback(cu,'cuStreamSynchronize',stream)
    def submit(self,job,guard,carry,source,argv):
        need(self.pending is None and job==self.next and carry.value and carry.value!=self.fn.value,'sequence')
        inspect=arrange(job,guard,self.out,self.cache.value,self.tags.value,source,argv)
        cu=self.cu
        self.pending=job,guard,argv,inspect
        # Device prefill 0 and host prefill 0 cannot be a successful ticket, byte by byte.
        cu('cuMemsetD8Async',self.cache,255-guard,U(CACHE+2*PAD),self.stream)
        cu('cuMemsetD8Async',self.tags,guard,U(TAGS+2*PAD),self.stream)
        cu('cuMemsetD8Async',U(self.tags.value+PAD),0,U(TAGS),self.stream)
        for (_,a),(_,v) in zip(argv,inspect,strict=True):
            cu('cuLaunchKernel',carry,510,1,1,128,1,1,0,self.stream,a,None)
            cu('cuLaunchKernel',self.fn,WIDTH,1,1,THREADS,1,1,0,self.stream,v,None)
    def finish(self):
        need(self.pending is not None,'no pending result')
        job,guard,_,_=self.pending
        self.cu('cuStreamSynchronize',self.stream)
        c.memset(self.host,0,c.sizeof(self.host))
        self.cu('cuMemcpyDtoH_v2',P(c.addressof(self.host)),self.tags,U(c.sizeof(self.host)))
        token=check_tickets(job,guard,bytes(self.host))
        self.pending=None;self.next+=1
        return token
