"""Read-only checks of a single idle card. Never starts or stops another process."""
from pathlib import Path
from time import perf_counter_ns as clock,sleep
import os,ctypes as c,math,sys
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from protocol import locked,need,release
class Client(c.Structure):
    _fields_=[('pid',c.c_uint),('bytes',c.c_uint64),('a',c.c_uint),('b',c.c_uint)]
def classify(table,old):
    need(table,'empty engine set')
    bad=0;total=0.;comp=0.
    for name,(state,u) in table.items():
        compute='compute' in name or 'cuda' in name
        if state not in (0,1):
            need(state==0xc0000bba and bool(old) and name not in old and not compute,'invalid engine')
            bad+=1;continue
        need(math.isfinite(u) and u>=0,'invalid usage')
        total+=u
        if compute:comp+=u
    need(len(table)>bad and total<35 and comp<.5,'external load')
    return bad,total,comp
def dependencies():
    folder=release/'r38/DV2-P0'
    locked(folder/'quiet.py','4124dd80ea17d6979c215d07575a11b26e77ffeff533cd5e44d5bbc54dd63fc2')
    locked(folder/'check_engine.py','bf08f922aea4a286cc377f7d0382a6a741d9654d6c2ce28d409df1bfe0d3f86d')
    locked(folder.parent/'DV2-Run/core.py','080f27eb73a876fb840a37dcc0f0882ceab719e80ef2bc63d5bae5838a56eb90')
    sys.path.insert(0,str(folder))
    import quiet,check_engine
    return quiet,check_engine
def verify_sample(z):
    need(z['C']<63 and z['limit']==z['enforced']==400 and not z['flags']&232,'thermal or limit')
    need(z['external']<35 and z['compute']<.5,'other clients')
class Monitor:
    def __init__(self,es,doc,quiet,eng):
        self.q=quiet
        self.doc=doc
        quiet.exclusive(es)
        card=quiet.health()
        need(card['name']=='NVIDIA GeForce RTX 5090 D v2' and card['driver']=='595.79','card')
        self.read=quiet.meter(es)
        self.dll=c.WinDLL(str(quiet.SYS/'nvml.dll'))
        self.h=c.c_void_p()
        need(self.dll.nvmlDeviceGetHandleByIndex_v2(0,c.byref(self.h))==0,'monitor')
        self.poll=eng.reader(es);self.old=set();self.external=None
        self.t0=clock();self.last=None
        doc.update(samples=[],checkpoints=[],rechecks=[],seen=False,final_check=False,after_release=False)
    def clients(self,kind):
        clients=(Client*512)();n=c.c_uint(512)
        f=getattr(self.dll,'nvmlDeviceGet'+kind+'RunningProcesses_v3')
        need(f(self.h,c.byref(n),clients)==0 and n.value<=512,'client list')
        return {r.pid for r in clients[:n.value]}
    def census(self):
        need(not self.q.competing(),'simultaneous workload')
        compute=self.clients('Compute');me=os.getpid()
        self.doc['seen']|=me in compute
        ext=compute-{me}
        other=ext-self.clients('Graphics')
        if other:other &= self.clients('Compute')-self.clients('Graphics')
        need(not other,'external compute')
        if self.external is None:self.external=ext
        return len(ext-self.external)
    def value(self,k,T):
        r=T()
        need(getattr(self.dll,'nvmlDeviceGet'+k)(self.h,c.byref(r))==0,'telemetry')
        return r.value
    def power(self):
        z=self.read()
        z['enforced']=self.value('EnforcedPowerLimit',c.c_uint)/1000
        need(z['C']<63 and z['limit']==z['enforced']==400 and not z['flags']&232,'device state')
        return z
    def guard(self,force=False):
        a=clock()-self.t0
        if not force and self.last is not None and a-self.last<205_000_000:
            self.doc['checkpoints'].append([a,-1])
            return
        mixed=self.census()
        census_end=clock()-self.t0
        values=self.poll()
        bad,total,work=classify(values,self.old)
        self.old=set(values)
        if bad:
            start=clock()-self.t0
            initial=self.power()
            initial.update(census0_ns=a,census1_ns=census_end,power0_ns=start,power1_ns=clock()-self.t0,
                           external=total,compute=work,new_mixed=mixed)
            verify_sample(initial)
            if len(self.doc['samples'])<12:
                need(initial['C']<60 and initial['W']<170 and initial['util']<25,'first idle read')
            before=clock()
            sleep(.09)
            more=self.poll();n,u,x=classify(more,self.old)
            self.old=set(more)
            delay=clock()-before
            need(n==0 and delay<350_000_000,'PDH recheck')
            retry_start=clock()-self.t0
            second=self.census()
            retry_end=clock()-self.t0
        t1=clock()-self.t0
        en=self.value('TotalEnergyConsumption',c.c_uint64)
        t2=clock()-self.t0
        if self.last is None:self.e0=en
        at=clock()-self.t0
        z=self.power()
        if bad:
            final=dict(z,census0_ns=retry_start,census1_ns=retry_end,power0_ns=at,power1_ns=clock()-self.t0,
                       external=u,compute=x,new_mixed=second)
            verify_sample(final)
            self.doc['rechecks'].append([len(self.doc['samples']),delay,bad,initial,final])
            total=max(total,u);work=max(work,x);mixed=max(mixed,second)
        z.update(start_ns=a,e0_ns=t1,e1_ns=t2,sample_ns=clock()-self.t0,delta_mJ=en-self.e0,
                 external=total,compute=work,new_mixed=mixed,retry_bad=bad)
        verify_sample(z)
        samples=self.doc['samples']
        need(not samples or (a>samples[-1]['sample_ns'] and z['delta_mJ']>=samples[-1]['delta_mJ']),'order')
        samples.append(z)
        need(len(samples)<5 or min(s['external'] for s in samples[-5:])<15,'persistent external load')
        self.doc['checkpoints'].append([a,len(samples)-1])
        self.last=a
        return z
    def ready(self):
        need(self.q.no_compute(),'not idle')
        for _ in range(12):
            sleep(1);z=self.guard(True)
            need(z['C']<60 and z['util']<25 and z['W']<170,'idle checks')
        need(self.q.no_compute(),'client appeared')
        print('IDLE 12',flush=True)
