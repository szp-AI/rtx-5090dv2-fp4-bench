"""Finite R36/61 test transport on an explicitly idle Windows x64 card.
CUDA Driver API only. No writes to card policy, miner, other processes or network.
"""
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns as clock,sleep
import ctypes as c,os,sys
from stream_protocol import *
P,U,J,F=c.c_void_p,c.c_size_t,c.c_uint,c.c_float
ref=c.byref
SKIP=M*3*16*32*16
LEGACY={'host.dll':'1b4214aca1e79f047a7e7725a399f0b9aed6df1ea831e1b24766d1bedd6a54f0',
        'engine.py':'c5bede4370c45e90ae1189a574153ed7ad7069eb44a7dd57dc71b43271f40e1b',
        'host.c':'dc976d13db1e333ba7ba6e00bd2673f94f360c93a80032ce00aca626dcc1207c',
        'frames.py':'f1146da6103b4c4afc4b8a5003c54c608706f97ea20e3fe1273aa3715eafed17',
        'preseal.py':'a7cd325883e4430f7af54fcd38fabe5bd6171ec7add08548f6d13e7e164314ef'}
R61='1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542'
def fixed(file,digest):
    need(file.is_file() and not file.is_symlink(),'fixture source')
    raw=file.read_bytes()
    need(sha(raw)==digest,'changed file '+file.name)
    return raw
def verify_sources(core,legacy):
    need(sys.flags.isolated and sys.dont_write_bytecode,'run with -I -B')
    need(c.sizeof(P)==8 and sys.byteorder=='little' and SKIP+M*9*4==I and WORDS*4==B,'ABI')
    for k,v in LEGACY.items():fixed(legacy/k,v)
    for line in fixed(core/'SHA256SUMS',R61).decode('ascii').splitlines():
        v,n=line.split('  ')
        need(Path(n).name==n,'path')
        fixed(core/n,v)
def imports(core,legacy):
    verify_sources(core,legacy)
    sys.path[:0]=[str(core),str(legacy)]
    import engine,frames,device,observer,preflight,protocol
    frames.fixtures()
    need(engine.I==I and engine.B==B and engine.L==EPOCH and frames.N==N,'legacy layout')
    return engine,frames,device,observer,preflight,protocol
def engines(epochs,engine,frames):
    items=[]
    for item in epochs:
        p=item['plan'];q=item['lock']
        need(p['native_binary']==LEGACY['host.dll'] and p['native_source']==LEGACY['host.c']
             and p['host_source']==LEGACY['engine.py'] and p['framing_source']==LEGACY['frames.py']
             and p['preseal_source']==LEGACY['preseal.py'] and frames.plan_context(p).hex()==q['context'],'sealed CPU plan')
        e=engine.Engine(p['nonce'],engine.weights(p['seed']))
        need(engine.negative(e,engine.Slot())==13,'negative controls')
        items.append(e)
    return items
def wait_idle(q,seconds):
    need(0<=seconds<=240,'finite wait')
    end=clock()+seconds*NS
    print('WAIT FOR EXCLUSIVE GPU',seconds,flush=True)
    while q.competing():
        need(clock()<end,'competing process during wait')
        sleep(.5)
    sleep(1.5)
class Slot:
    def __init__(self,make):
        import numpy as np
        self.data=make(I)
        self.echo_all=make(I+2*PAD)
        self.result_all=make(B+2*PAD)
        self.ref=np.empty(WORDS,'<u4')
        self.echo=self.echo_all[PAD:-PAD]
        self.test=self.result_all[PAD:-PAD].view('<u4')
        self.a,self.b,self.r=[x.ctypes.data for x in (self.data,self.test,self.ref)]
        self.views=tuple(memoryview(x).cast('B').toreadonly() for x in (self.echo,self.test,self.ref))
        need(all(len(x)==n for x,n in zip(self.views,(I,B,B))) and len(set([self.a,self.b,self.r,self.echo.ctypes.data]))==4,'buffers')
        self.poison()
    def poison(self):
        for x in (self.echo_all,self.result_all):
            x[:PAD].fill(0xa5);x[-PAD:].fill(0xa5)
    def check(self):
        import numpy as np
        for arr in (self.result_all,self.echo_all):
            need((arr[:PAD]==0x96).all() and (arr[-PAD:]==0x96).all(),'input/output boundary')
        need(np.array_equal(self.data,self.echo),'GPU input readback')
class CPU:
    """In-process rehearsal. Creates no device context and reports no TOPS."""
    def __init__(self,engines):
        import numpy as np
        self.engines=engines;self.slots=[Slot(lambda n:np.empty(n,'u1')) for _ in range(RING)]
    def transfer(self,s,epoch,rounds=32768):
        need(rounds==32768,'CPU mode scope')
        s.echo_all.fill(0x96);s.result_all.fill(0x96);s.echo[:]=s.data
        self.engines[epoch].emulate(s)
    def received(self,s):return (0,0,0)
    def sync(self):pass
class GPU:
    """One compute stream. Upload and read streams use explicit dependencies.
    No event is reused until its prior copies and all CPU readers have completed.
    """
    def __init__(self,stack,watch,device,tag,g,image,doc):
        import numpy as np
        need(sha(image)==g['image'],'CUDA binary')
        self.g=g
        self.cu,self.compute,_,_,fs,caps,alloc=device.card(stack,{tag:g},{tag:image},watch.q.SYS)
        self.fn=fs[tag];doc['capacity']=caps[tag]
        self.upload=P();self.download=P()
        for v in [self.upload,self.download]:
            self.cu('cuStreamCreate',ref(v),1)
            stack.callback(self.cu,'cuStreamDestroy_v2',v)
        def pin(n):
            addr=P()
            self.cu('cuMemAllocHost_v2',ref(addr),U(n))
            stack.callback(self.cu,'cuMemFreeHost',addr)
            need(addr.value and addr.value%16==0,'host alignment')
            return np.ctypeslib.as_array((c.c_ubyte*n).from_address(addr.value))
        self.slots=[]
        for k in range(RING):
            s=Slot(pin)
            s.dinput=alloc(I+2*PAD)
            s.dout=alloc(B+2*PAD)
            s.args=[U(s.dinput.value+PAD),U(s.dinput.value+PAD+SKIP),U(s.dout.value+PAD),J(32768)]
            s.argv=(P*4)(*(c.addressof(x) for x in s.args))
            s.events=[P() for _ in range(5)]
            for i,v in enumerate(s.events):
                self.cu('cuEventCreate',ref(v),int(i==4))
                stack.callback(self.cu,'cuEventDestroy_v2',v)
            self.slots.append(s)
        # LIFO: complete all streams before any pinned or device storage is freed.
        stack.callback(self.sync)
    def sync(self):
        for stream in (self.upload,self.compute,self.download):
            self.cu('cuStreamSynchronize',stream)
    def transfer(self,s,epoch,rounds=32768):
        need(rounds in (1,32768),'rounds');s.args[-1].value=rounds
        a,b,t,z,x=s.events;up=self.upload;down=self.download;stream=self.compute
        cu=self.cu;g=self.g
        cu('cuEventRecord',a,up)
        cu('cuMemsetD8Async',s.dinput,0x96,U(I+2*PAD),up)
        cu('cuMemcpyHtoDAsync_v2',s.args[0],P(s.a),U(I),up)
        cu('cuMemsetD8Async',s.dout,0x96,U(B+2*PAD),up)
        cu('cuEventRecord',b,up)
        cu('cuStreamWaitEvent',stream,b,0)
        cu('cuEventRecord',t,stream)
        cu('cuLaunchKernel',self.fn,g['grid'],1,1,g['nt'],1,1,0,stream,s.argv,None)
        cu('cuEventRecord',z,stream)
        cu('cuStreamWaitEvent',down,z,0)
        cu('cuMemcpyDtoHAsync_v2',P(s.result_all.ctypes.data),s.dout,U(B+2*PAD),down)
        cu('cuMemcpyDtoHAsync_v2',P(s.echo_all.ctypes.data),s.dinput,U(I+2*PAD),down)
        cu('cuEventRecord',x,down)
    def received(self,s):
        a,b,t,z,x=s.events
        self.cu('cuEventSynchronize',x)
        def elapsed(start,end):
            ms=F()
            self.cu('cuEventElapsedTime',ref(ms),start,end)
            need(0<ms.value<1000,'event duration')
            return round(ms.value*1e6)
        return elapsed(a,b),elapsed(t,z),elapsed(z,x)
    def controls(self,mat,indices,watch):
        import numpy as np
        results=[]
        for j in indices:
            (panels,desc),answer,n=mat[j];s=self.slots[j%RING]
            need((panels.nbytes,desc.nbytes,answer.nbytes)==(SKIP,I-SKIP,B),'reference geometry')
            s.data[:SKIP]=panels.view('u1').reshape(-1)
            s.data[SKIP:]=desc.view('u1').reshape(-1)
            s.poison()
            watch.guard()
            self.transfer(s,0,n)
            events=self.received(s);s.check()
            need(np.array_equal(s.test,answer.view('<u4').reshape(-1)),'random layout or result')
            results.append([j,n,[sha(s.echo[:SKIP]),sha(s.echo[SKIP:])],sha(s.test),events[1]])
        return results
