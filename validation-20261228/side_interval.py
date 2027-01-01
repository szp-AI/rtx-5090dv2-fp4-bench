"""For descriptive observation only. Never authorizes device work or amends safety thresholds.
Every query remains subject to full validation. A malformed reading is recorded
as absent on BOTH paths. Re-establish continuity at the next valid baseline.
"""
from contextlib import contextmanager,ExitStack
from pathlib import Path
import os,sys,time,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import side_load as sl
es=sl.es
require=sl.require
REASONS=('invalid','other_code','nonfinite','negative','new_bad','main_bad','peer_bad','elsewhere_bad')
WIDTH=len(REASONS)
def reasons(rows,binding,clients,prior):
    target,known=binding
    require(type(rows)is dict and rows and target in known,'census')
    issue=[0]*WIDTH
    keys=set();groups=set();main=other=0
    for name,(code,x) in rows.items():
        pid,adapter,phys,node,engine=es.instance(name)
        key=pid,adapter,phys,node
        require(key not in keys and adapter in known and (adapter!=target or phys==0),'identity')
        keys.add(key)
        here=adapter==target and engine=='3d'
        if here:
            groups.add(node)
            if pid in clients:main+=1
            else:other+=1
        require(type(code)is int and 0<=code<2**32 and type(x) in (float,int),'counter fields')
        reason=None
        if code==0xc0000bba:reason=0
        elif code not in (0,1):reason=1
        elif not math.isfinite(x):reason=2
        elif x<0:reason=3
        if reason is not None:
            issue[reason]+=1
            if prior is not None and name not in prior:issue[4]+=1
            issue[5 if here and pid in clients else 6 if here else 7]+=1
    require(len(groups)==1 and main and other,'one target and two groups')
    node=groups.pop()
    for name in rows:
        pid,adapter,_,n,engine=es.instance(name)
        require(adapter!=target or n!=node or engine=='3d','alias')
    return node,issue

class Pair:
    def __init__(self,identity,clients):
        self.id=identity;self.clients=clients;self.prior=[None,None]
        self.engine=None;self.chain=None
    def add(self,x,y):
        require(isinstance(x,dict)and isinstance(y,dict),'two arrays')
        results=[reasons(r,self.id,self.clients,p) for r,p in zip((x,y),self.prior)]
        self.prior=[set(x),set(y)]
        group=results[0][0]
        require(group==results[1][0]and self.engine in (None,group),'engine drift')
        self.engine=group
        failures=results[0][1]+results[1][1]
        if any(failures):
            # Drop the entire boundary, including a clean companion. Never fill it.
            self.chain=None
            return None,failures
        if self.chain is None:self.chain=es.Continuity(self.id)
        self.chain.observe(x,y,os.getpid())
        a=sl.same(x,self.id,self.clients);b=sl.same(y,self.id,self.clients)
        require(a[0]==b[0]==group,'group')
        return list(a[1:]+b[1:]),failures

@contextmanager
def collect(anchor):
    binding=es.am.bind(anchor)
    clients=es.clients()
    require(clients,'no active client group')
    state=Pair(binding,clients)
    with ExitStack() as stack:
        first=es.query(stack);second=es.query(stack)
        def sample():
            require(es.clients()==clients,'client group changed')
            wall=time.time_ns();tick=time.perf_counter_ns()
            x=first();y=second()
            end=time.perf_counter_ns()
            require(es.clients()==clients,'client group changed')
            loads,rejected=state.add(x,y)
            return wall,tick,end,loads,rejected
        def check():
            require(es.am.bind(anchor)==binding,'adapter changed')
        yield sample,check
        check()
