"""Exercise a complete 360-job cycle for each receiver using a CPU call recorder."""
from pathlib import Path
from types import SimpleNamespace as Box
from time import perf_counter_ns
import sys,ctypes as c
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents124 import g,rotor
import queue124 as b
def phase(m,i):
    if not m:return i%30
    t=(rotor.Q[m][i%12]+i//12)%30
    if m!=1:return t
    return next(k for k in range(30) if 7*k%30==rotor.OFFSETS[t])
from route115 import need
from mock107 import rejected
from queue124 import Ptr,Addr,PAD,B,I
def run(label):
    code=g.r.identity(106,'c31')
    desc=g.describe(label);m=desc['fold']
    q=b.Prefix.__new__(b.Prefix)
    q.slots=[];q.origin=perf_counter_ns();q.storage=[];q.fold=m;q.desc=desc
    q.logs=[];q.open=[None]*6;q.readers=5;q.jobs=0
    def take(page,final,n,r,mark):
        i=len(q.logs)
        need(n==m and page is q.storage[i%6] and final==i and r==phase(m,i) and mark==b.marker(i),'receipt')
    q.check=Box(consume=take)
    for j in range(6):
        src=(j+1)<<34;dst=src+(1<<26)
        args,program=b.d.pack(src,dst,code)
        q.slots.append(Box(pending=False,events=list(range(200+j*6,206+j*6)),args=args,program=program,
          src=Addr(src),dst=Addr(dst),result=Box(ctypes=Box(data=src+(1<<27))),
          back=Box(ctypes=Box(data=src+(1<<28))),a=src+(1<<29)))
        q.storage.append(Box(ctypes=Box(data=src+(1<<30)),nbytes=2*PAD+desc['bytes']))
    plans=rotor.build(q.slots,q.storage,m)
    calls=[]
    def emit(name,*args):
        calls.append((name,tuple(t.value if isinstance(t,(Ptr,Addr)) else t for t in args)))
    dev=b.Device.__new__(b.Device)
    vars(dev).update(v=code,cu=emit,prefix=q,plans=plans,groups=0,launches=0,main=40,up=30,down=50,fn=20)
    def expect(name,*args):
        need(calls.pop(0)==(name,args),'wrong '+name)
    count=total=neg=0
    for i in range(360):
        j=i%6;s=q.slots[j];page=q.storage[j]
        addr=page.ctypes.data;src=s.src.value;dst=s.dst.value;ev=s.events
        s.token=b.marker(i);s.ref=i
        neg+=rejected(lambda:b.Device.launch(dev,s,True))
        neg+=rejected(lambda:b.Device.launch(dev,q.slots[(i+1)%6],False))
        b.Device.launch(dev,s,False)
        neg+=rejected(lambda:q.consume(i))
        neg+=rejected(lambda:b.Device.launch(dev,s,False))
        # Actual receive arrays are exercised separately in memory115.py.
        b.d.Driver.download(dev,s)
        neg+=rejected(lambda:b.d.Driver.download(dev,s))
        expect('cuEventRecord',ev[0],30)
        expect('cuMemsetD8Async',src,s.token,I+32768,30)
        expect('cuMemcpyHtoDAsync_v2',src+PAD,s.a,I,30)
        expect('cuMemsetD8Async',dst,s.token,B+32768,30)
        expect('cuMemsetD8Async',dst+PAD,0x70,B,30)
        expect('cuEventRecord',ev[1],30)
        expect('cuStreamWaitEvent',40,ev[1],0)
        expect('cuEventRecord',ev[2],40)
        cursor=addr+PAD
        for l,(values,argv) in enumerate(s.program):
            expect('cuLaunchKernel',20,510,1,1,128,1,1,0,40,argv,None)
            need(list(argv)==[c.addressof(x) for x in values],'kernel pointers')
            need([v.value for v in values]==[src+PAD,src+PAD+12533760,dst+PAD,8*(((l+1)*4096)//31-(l*4096)//31),int(l>0)],'chain')
            if l==30:continue
            spans=[(dst,PAD),(dst+PAD+B,PAD)]
            for k in range(m):
                strip=(l+7*phase(m,i)+k*(30//m))%30
                spans.append((dst+PAD+557056*strip,557056))
            for offset,length in spans:
                expect('cuMemcpyDtoHAsync_v2',cursor,offset,length,40)
                cursor+=length;count+=1;total+=length
        need(cursor==addr+PAD+desc['bytes'],'page')
        expect('cuEventRecord',ev[3],40)
        expect('cuStreamWaitEvent',50,ev[3],0)
        expect('cuEventRecord',ev[4],50)
        expect('cuMemcpyDtoHAsync_v2',s.result.ctypes.data,dst,B+32768,50)
        expect('cuMemcpyDtoHAsync_v2',s.back.ctypes.data,src,I+32768,50)
        expect('cuEventRecord',ev[5],50)
        need(not calls,'extra call')
        neg+=rejected(lambda:q.consume(i+6))
        q.consume(i)
        neg+=rejected(lambda:q.consume(i))
    need(len(q.close(360)['marks'])==360 and total==desc['bytes']*360 and count==desc['copies']*360 and dev.launches==11160,'totals')
    return dev.launches,count,total,neg
if __name__=='__main__':
    report=[run(k) for k in g.p.NEW]
    print('R124 recorded calls only, kernels, copies, bytes, rejected',*[sum(v) for v in zip(*report)])
