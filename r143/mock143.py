"""Validate all event and argument slots on the CPU. This test never executes a real kernel."""
from pathlib import Path
from contextlib import ExitStack
from copy import deepcopy
import sys,ctypes as ct
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan143 as p,submit143 as s
from plan143 import need,enc
class Fake:
    def __init__(self,flag=1):
        self.alive={};self.uid=10;self.flag=flag
    def fresh(self):
        self.times={1:0,11:0,12:0};self.events={};self.log=[];self.count=0;self.done=False
    def __call__(self,n,*args):
        if n=='cuDeviceGetAttribute':
            need(args[1:]==(31,0),'capability query')
            args[0]._obj.value=self.flag
        elif n in ('cuEventCreate','cuStreamCreate'):
            self.uid+=1
            need(args[1]==int(n=='cuStreamCreate'),'flags')
            args[0]._obj.value=self.uid
            self.alive[self.uid]=n[2:-6]
        elif n.endswith('Destroy_v2'):
            need(self.alive.pop(args[0].value)==n[2:-10],'handle ownership')
        elif n=='cuEventRecord':
            ev,stream=[v.value for v in args]
            need(ev not in self.events,'event reuse')
            self.events[ev]=self.times[stream]
            self.log.append(('mark',ev,stream))
        elif n=='cuStreamWaitEvent':
            stream,ev,flag=args
            x=stream.value;v=ev.value
            need(flag==0,'wait flags')
            self.times[x]=max(self.times[x],self.events[v])
            self.log.append(('wait',x,v))
        elif n=='cuLaunchKernel':
            fn,g,gy,gz,nt,y,z,shared,stream,arg,last=args
            need((gy,gz,y,z,shared,last)==(1,1,1,1,0,None),'shape')
            self.times[stream.value]+=10+self.count
            self.count+=1
            self.log.append(('run',fn.value,g,nt,stream.value,list(arg)))
        elif n=='cuStreamSynchronize':
            need(args[0].value==1 and self.times[1]==max(self.times.values()),'terminal dependency')
            self.done=True
            self.log.append(('sync',1))
        else:
            need(n=='cuEventElapsedTime' and self.done,'unobserved work')
            ms,a,b=args
            ms._obj.value=self.events[b.value]-self.events[a.value]
            self.log.append(('elapsed',a.value,b.value))
def wanted(tag,idx,packs):
    items=[('mark',2,1)]
    order=p.plan()['packets'][tag];group=p.plan()['bundles'][idx]
    for j,(name,ix,stream) in enumerate(zip(order,group,[11,12,11,11],strict=True)):
        if j<3:items.append(('wait',stream,2 if tag[0]=='P' else (2,14,16)[j]))
        v=p.plan()['arms'][name]
        args=([1000*1024*ix+256,1000*1024*ix+512,500000000+j*16744448+16384,1 if not idx else 32768])
        cells,refs=packs[j]
        need([t.value for t in cells]==args and [type(t) for t in cells]==[s.U]*3+[s.J],'four typed operands')
        items.extend([('mark',13+j*2,stream),
            ('run',100+(p.BASE,*p.HIGH).index(name),v['grid'],v['nt'],stream,[ct.addressof(t) for t in cells]),
            ('mark',14+j*2,stream)])
    items.extend([('wait',1,16),('wait',1,20),('mark',3,1),('sync',1),('elapsed',2,3)])
    for a,b in ((13,14),(15,16),(17,18),(19,20)):
        items.extend([('elapsed',2,a),('elapsed',2,b),('elapsed',a,b),('elapsed',b,3)])
    return items
def rejects(fn,*args):
    try:fn(*args)
    except ValueError:return 1
    raise AssertionError('invalid trace admitted')
def run(pipe):
    p.verify()
    fail=0;scenarios=[]
    with ExitStack() as stack:
        fail+=rejects(s.attach,stack,Fake(0))
        fake=Fake()
        streams,pairs=s.attach(stack,fake)
        root,start,stop=map(s.P,[1,2,3])
        funcs={x:s.P(j+100) for j,x in enumerate((p.BASE,*p.HIGH))}
        ins=[(s.U(i*1024000+256),s.U(i*1024000+512)) for i in range(9)]
        out=s.U(500000000)
        for t in p.TAGS:
            for i in range(9):
                fake.fresh()
                packs=s.arguments(ins,out,i)
                ns=iter([10,11,12,50000000])
                d=s.execute(fake,root,start,stop,streams,pairs,funcs,packs,t,0,lambda:next(ns))
                need(fake.log==wanted(t,i,packs) and len(fake.log)==37,'exact dispatch')
                need((d['begin_ns'],d['submit_ns'],d['submitted_ns'],d['end_ns'])==(10,11,12,50000000),'bracket')
                total=d['event_ns'];spans=d['spans']
                dual=t.startswith('P/')
                need(total==(35000000 if dual else 46000000),'simulated join')
                limits=s.consistency(t,total,spans)
                if dual:
                    need(limits[0]<=11000000<=limits[1],'envelope intersection')
                    fail+=rejects(s.consistency,'Q',total,spans)
                else:need(limits==[0,0],'serial')
                if i==0:scenarios.append([t,total,spans,limits])
                for col in range(17):
                    bad=deepcopy(spans)
                    if col==16:fail+=rejects(s.consistency,t,total+1000000,bad)
                    else:
                        bad[col//4][col%4]+=1000000
                        fail+=rejects(s.consistency,t,total,bad)
    need(not fake.alive and fail==1558,'resources and controls')
    if pipe:print(enc(['synthetic event log',scenarios]).decode())
    else:print('CPU event simulation, 90 packets, 360 kernels, 3330 calls, rejected',fail,'No measurement')
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--pipe']),'mode')
    run(len(sys.argv)>1)
