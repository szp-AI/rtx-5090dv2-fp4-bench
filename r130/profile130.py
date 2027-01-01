"""CPU-only execution of the real profile controller. Substitute device I/O, timing and launches, never the plan lookup."""
from pathlib import Path
from types import SimpleNamespace as Bag,FunctionType,CodeType
from contextlib import ExitStack
from unittest.mock import patch
from copy import deepcopy
import sys,dis,builtins,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r126').is_dir() else HERE.parent/'release'
SEAL='220441062d8f74f6437280d3d00bd8e8db81510c599095ceadcee840b127a05b'
def need(test,reason):
    if not test:raise ValueError(reason)
def unresolved(modules):
    bad=set();visited=set()
    def visit(code,env):
        if code in visited:return
        visited.add(code)
        for i in dis.get_instructions(code):
            if i.opname=='LOAD_GLOBAL' and i.argval not in env and i.argval not in vars(builtins):
                bad.add((code.co_qualname,i.argval))
        for x in code.co_consts:
            if type(x) is CodeType:visit(x,env)
    def examine(f,mod):
        if type(f) is FunctionType and f.__module__==mod.__name__:
            visit(f.__code__,f.__globals__)
    for m in modules:
        for x in list(vars(m).values()):
            if isinstance(x,type) and x.__module__==m.__name__:
                for value in vars(x).values():examine(value,m)
            examine(x,m)
    return bad
def pinned():
    folder=ROOT/'r126'
    f=folder/'SHA256SUMS'
    need(not f.is_symlink() and hashlib.sha256(f.read_bytes()).hexdigest()==SEAL,'prior manifest')
    for line in f.read_text('ascii').splitlines():
        h,n=line.split('  ')
        need(Path(n).name==n and not (folder/n).is_symlink() and
             hashlib.sha256((folder/n).read_bytes()).hexdigest()==h,'prior contents')
    return folder
class Fake:
    Empty=object();Availability=object()
    def __init__(self,z,fault):
        self.z=z;self.ctx=Bag(value=None)
        self.image=bytearray(z['availability_bytes'])
        self.events=[];self.groups=0;self.ranges=0;self.fault=fault
        self.dll=object()
    def WinDLL(self,name):
        need(Path(name).name=='nvcuda.dll','driver name')
        return self.dll
    def check(self,dll,func,arg):
        need(dll is self.dll and func=='cuInit' and arg==0,'initialization')
        self.events.append('initialize')
    def param(self,t,*args):return (t,args)
    def api(self,name,params):
        k,args=params
        if name in ('ProfilerInitialize','ProfilerDeInitialize'):
            need(k is self.Empty and not args,'profiler flags')
        else:
            need(name=='ProfilerGetCounterAvailability' and k is self.Availability and
                 args[0] is self.ctx and self.ctx.value==1,'availability')
            if len(args)==1:
                self.events.append('query')
                return Bag(f1=0 if self.fault=='size' else len(self.image))
            need(len(args)==3 and args[1]==len(self.image) and args[2] is self.image,'availability fetch')
        self.events.append(name)
    def P(self):return self.ctx
    def ref(self,p):return p
    def buf(self,n):
        need(n==len(self.image),'buffer length')
        return self.image
    def ptr(self,b):return b
    def cu(self,name,p):
        need(name=='cuCtxGetCurrent' and p is self.ctx,'context request')
        if self.fault!='context':p.value=1
    def configure(self,api,ctx,src,columns):
        need(src is self.image and api==self.api and columns==self.z['groups'][0]['metrics'],'plan arguments')
        self.events.append('configure')
        ctx.callback(self.events.append,'release')
        return None,columns,bytes(0 if self.fault=='config' else self.z['device_sizes']['EATRW'])
    def capture(self,api,ctx,image,metrics,order,execute,nop,flag):
        need(api==self.api and ctx is self.ctx and image is self.image and flag is True,'range context')
        group=deepcopy(self.z['groups'][self.groups])
        need(metrics==group['metrics'] and len(order)==16 and nop() is None,'range setup')
        times=[execute(*x,self.push,self.pop) for x in order]
        need(times==group.pop('event_ns'),'returned events')
        group['ms']=times
        if self.fault=='counter':group['raw'][0]['counters'][2]+=1
        self.groups+=1
        return group
    def push(self):pass
    def pop(self):pass
    def launch(self,w,doc,phase,index,slot,tag,push,pop):
        r=self.z['rows'][len(doc['rows'])]
        need((phase,index,slot,tag)==tuple(r[f] for f in ('phase','index','slot','tag')) and
             (push,pop)==(self.push,self.pop),'launch sequence')
        doc['rows'].append(r)
        self.ranges+=1
        return r['event_ns']
    def timing(self,w,doc):
        need(self.events[-2:]==['configure','release'] and doc['device_sizes']==self.z['device_sizes'],'plan before acquisition')
        doc['rows'].extend(v for v in self.z['rows'] if v['phase']!='profiled')
    def receiver(self,es,watch,doc,arms,images,buffers,epoch,stage):
        doc['device_capacity']=self.z['device_capacity']
        return Bag(cu=self.cu,finish=lambda:'returned')
def call(core,runner,k,z,fault=None):
    fake=Fake(z,fault)
    spec=runner.p.schema()
    data=dict(plan={k:spec},profiles={k:spec},profiler=(fake,fake.api,{}),images={},rows={k:[]},inputs=[],prefixes={})
    doc=dict(proof_capacity=z['device_capacity'],rows=[],groups=[])
    monitor=Bag(q=Bag(SYS=Path('.')),guard=lambda x:None)
    try:
        with ExitStack() as es:
            for parent,n,alt in ((core,'c',fake),(core,'Receiver',fake.receiver),(runner,'timing',fake.timing),
                                 (runner,'launch',fake.launch)):
                es.enter_context(patch.object(parent,n,alt))
            if k==113:es.enter_context(patch.object(core.t.buf,'program',lambda *args:None))
            es.enter_context(patch.object(core,'print',lambda *x,**kw:None,create=True))
            result=core.profile(es,monitor,None,doc,data,k)
    finally:need(fake.events and fake.events[-1]=='ProfilerDeInitialize','profiler cleanup')
    need(result=='returned' and doc['groups']==z['groups'] and doc['rows']==z['rows'],'replay mismatch')
    need(fake.events==['initialize','ProfilerInitialize','query','ProfilerGetCounterAvailability',
                       'configure','release','ProfilerDeInitialize'],'call order')
    need(fake.groups==len(spec['order']) and fake.ranges==fake.groups*16,'range count')
    return fake.ranges
def verify(core,runner,k,z):
    count=call(core,runner,k,z)
    for fault in ('context','size','config','counter'):
        try:call(core,runner,k,z,fault)
        except ValueError as e:
            need(str(e) in ('current context','availability size','metrics','active or tensor count'),'failure site')
        else:raise ValueError('missed '+fault)
    return count
def cli():
    old=sys.argv[1:]==['--prior']
    need(old or len(sys.argv)==1,'arguments')
    if old:
        sys.path.insert(0,str(pinned()))
        import core126 as core,parents126 as h,test126 as t
    else:
        sys.path.insert(0,str(HERE))
        import core130 as core,parents130 as h,test130 as t
    z=t.trials.full()
    findings=unresolved([core,h,h.runner])
    if old:
        need(findings=={('profile','plans')},'prior finding')
        try:call(core,h.runner,'trial',z)
        except NameError as err:
            need(err.name=='plans','unexpected unresolved name')
            print('CPU only. Prior controller reproduced the plans lookup failure before timing.')
        else:raise ValueError('prior behavior')
    else:
        need(not findings,'global lookup')
        print('CPU only. Trial controller checked',verify(core,h.runner,'trial',z),'ranges and four faults.')
if __name__=='__main__':cli()
