"""Same upload and delayed return queues as R74 with a verified grid and call list."""
from pathlib import Path
import sys,os,ctypes as c
sys.path.insert(0,str(Path(__file__).resolve().parent))
import route107 as r,transfer70 as t
from fresh107 import need,sha,pin,enc,ROOT,D
from transfer70 import Ptr,Addr,UInt,ref,I,B,PAD,SKIP
def pack(src,dst,variant):
    ab=[Addr(src+PAD),Addr(src+PAD+SKIP),Addr(dst+PAD)]
    need(all(v.value%16==0 for v in ab),'alignment')
    out=[]
    for row in variant['args']:
        values=ab+[UInt(x) for x in row]
        out.append((values,(Ptr*len(values))(*(c.addressof(v) for v in values))))
    return ab,out
def validate(executable):
    need(enc(executable)==enc(r.identity(executable['study'],executable['tag'])),'unrecognized variant')
def build(compiler,directory):
    import proof105,proof101
    need(os.name=='nt' and c.sizeof(Ptr)==8 and not directory.exists(),'new local cache required')
    programs=r.supported()
    folder=compiler.resolve(strict=True)
    loaded={93:r.plan83.choose82.compile_picks(folder),
            106:proof105.prepare(folder,r.spec(106))[0],
            101:proof101.prepare(folder,r.spec(101))[0],
            96:r.plan96.choose95.compile_picks(folder)}
    blobs={q['image']:loaded[q['study']][q['module']] for q in programs}
    need(len(blobs)==20 and all(sha(b)==key for key,b in blobs.items()),'compiler and code')
    directory.mkdir()
    for h,b in blobs.items():
        with (directory/(h+'.cubin')).open('xb') as f:f.write(b)
    need(all(load(directory,v)==blobs[v['image']] for v in programs),'cache')
    return len(blobs)
def load(directory,executable):
    validate(executable)
    h=executable['image']
    return pin(directory/(h+'.cubin'),h)
class Driver(t.Driver):
    def __init__(self,es,watch,entry,code):
        import device,numpy as np
        v=entry['executable']
        validate(v)
        self.v=v
        name=v['module']
        arms={name:dict(image=v['image'],nt=v['threads'],reg=v['reg'])}
        need(sha(code)==v['image'] and os.name=='nt' and I==12552120 and SKIP==12533760 and
             B==16711680 and PAD==16384 and device.STRIDE==B+2*PAD,'layout')
        self.cu,self.main,_,_,fn,caps,alloc=device.card(es,arms,{name:code},watch.q.SYS)
        cu=self.cu;self.fn=fn[name]
        need(caps=={name:entry['blocks']},'different residency')
        self.blocks=caps[name]
        self.up=Ptr();self.down=Ptr()
        for stream in (self.up,self.down):
            cu('cuStreamCreate',ref(stream),1);es.callback(cu,'cuStreamDestroy_v2',stream)
        def page(n):
            p=Ptr()
            cu('cuMemAllocHost_v2',ref(p),Addr(n));es.callback(cu,'cuMemFreeHost',p)
            return np.ctypeslib.as_array((c.c_uint8*n).from_address(p.value))
        self.slots=[]
        for _ in range(D):
            s=t.Slot(page)
            s.src=alloc(I+2*PAD);s.dst=alloc(B+2*PAD)
            s.args,s.program=pack(s.src.value,s.dst.value,v)
            s.events=[Ptr() for _ in range(6)]
            for j,x in enumerate(s.events):
                cu('cuEventCreate',ref(x),int(j==5));es.callback(cu,'cuEventDestroy_v2',x)
            self.slots.append(s)
        free=Addr();total=Addr()
        cu('cuMemGetInfo_v2',ref(free),ref(total))
        need(free.value>=4*2**30,'memory headroom')
        self.groups=0;self.launches=0
        es.callback(self.sync)
    def launch(self,s,host):
        need(host is False and not s.pending,'submission')
        cu=self.cu;up=self.up;core=self.main
        a,b,k,z,_,_=s.events
        cu('cuEventRecord',a,up)
        cu('cuMemsetD8Async',s.src,s.token,Addr(I+2*PAD),up)
        cu('cuMemcpyHtoDAsync_v2',s.args[0],Ptr(s.a),Addr(I),up)
        cu('cuMemsetD8Async',s.dst,s.token,Addr(B+2*PAD),up)
        cu('cuEventRecord',b,up)
        cu('cuStreamWaitEvent',core,b,0)
        cu('cuEventRecord',k,core)
        for _,argv in s.program:
            cu('cuLaunchKernel',self.fn,self.v['grid'],1,1,self.v['threads'],1,1,0,core,argv,None)
        cu('cuEventRecord',z,core)
        self.launches+=len(s.program);self.groups+=1
        s.pending=True
if __name__=='__main__':
    need(len(sys.argv)==4 and sys.argv[1]=='--build' and sys.flags.isolated and sys.dont_write_bytecode,
        'isolated host compiler and new local cache')
    print('Verified assemblies without a device run',build(Path(sys.argv[2]),Path(sys.argv[3])))
