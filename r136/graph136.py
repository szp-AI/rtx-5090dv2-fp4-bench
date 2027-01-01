"""Serial CUDA graphs for the existing R104 carry kernels. Importing this module never opens a driver."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick
import ctypes as c
P,U,I,S,L=c.c_void_p,c.c_uint,c.c_int,c.c_size_t,c.c_uint64
Args=c.POINTER(P)
ref=c.byref
def need(q,s):
    if not q:raise ValueError(s)
class Param(c.Structure):
    _fields_=[('func',P),('gx',U),('gy',U),('gz',U),('bx',U),('by',U),('bz',U),('shared',U),
              ('args',Args),('extra',Args),('kern',P),('ctx',P)]
def abi():
    need(c.sizeof(P)==c.sizeof(S)==c.sizeof(L)==8 and c.sizeof(U)==4 and c.sizeof(Param)==72 and
         [getattr(Param,k).offset for k,t in Param._fields_]==[0,8,12,16,20,24,28,32,40,48,56,64],'x64 graph ABI')
def geometry(cu,fn):
    abi()
    for j,(want,width) in enumerate([(0,8),(8,8),(16,8),(24,4),(28,4)]):
        off=S();size=S()
        cu('cuFuncGetParamInfo',fn,S(j),ref(off),ref(size))
        need((off.value,size.value)==(want,width),'carry argument offsets')
def values(pack):
    cells,raw=pack
    need(len(cells)==len(raw)==5 and all(type(x) is y for x,y in zip(cells,(S,S,S,U,U),strict=True)),
         'argument types')
    need([c.addressof(x) for x in cells]==list(raw),'argument pointers')
    return tuple(v.value for v in cells)
def validate(packs):
    n=len(packs)
    need(n in (1,16,24,31,32,64),'chain size')
    result=[values(p) for p in packs]
    base=result[0][:3]
    need(len(set(base))==3 and all(x and x%8==0 for x in base) and all(p[:3]==base for p in result),'buffer addresses')
    if n==1 and result[0][3]==1:
        need(result[0][-1]==0,'short start')
    else:
        want=[(8*(((j+1)*4096//n)-(j*4096//n)),int(j>0)) for j in range(n)]
        need([v[3:] for v in result]==want,'carry rounds')
    return result
def inspect(cu,graph,nodes,fn,values):
    # Query node and edge sets rather than assuming CUDA returns insertion order.
    n=len(nodes);count=S()
    want=[x.value for x in nodes]
    need(len(set(want))==n and all(want),'node creation')
    cu('cuGraphGetNodes',graph,None,ref(count))
    need(count.value==n,'node count')
    got=(P*n)()
    cu('cuGraphGetNodes',graph,got,ref(count))
    need(count.value==n and set(got)==set(want),'node set')
    count=S()
    cu('cuGraphGetEdges_v2',graph,None,None,None,ref(count))
    need(count.value==n-1,'edge count')
    if n>1:
        x=(P*(n-1))();y=(P*(n-1))()
        cu('cuGraphGetEdges_v2',graph,x,y,None,ref(count))
        need(count.value==n-1 and set(zip(x,y))==set(zip(want,want[1:])),'chain edges')
    for node,row in zip(nodes,values,strict=True):
        kind=I(-1)
        cu('cuGraphNodeGetType',node,ref(kind))
        need(kind.value==0,'kernel node')
        params=Param()
        cu('cuGraphKernelNodeGetParams_v2',node,ref(params))
        need(params.func==fn.value and (params.gx,params.gy,params.gz)==(510,1,1) and
             (params.bx,params.by,params.bz)==(128,1,1) and params.shared==0 and
             params.args and not params.extra,'kernel selection and ABI')
        for j,(v,width) in enumerate(zip(row,(8,8,8,4,4),strict=True)):
            addr=params.args[j]
            need(addr and int.from_bytes(c.string_at(addr,width),'little')==v,'captured parameter')
class Graph:
    """Object and argument storage live until the owning stack is closed. Calls use one stream."""
    def __init__(self,owner,cu,stream,fn,packs):
        self.live=False
        self.cu=cu;self.stream=stream
        self.inputs=packs
        origin=tick()
        geometry(cu,fn)
        self.expected=validate(packs)
        need(type(stream) is P and type(fn) is P and stream.value and fn.value,'stream and function')
        graph=P();ex=P();nodes=[]
        with ExitStack() as tmp:
            cu('cuGraphCreate',ref(graph),U(0))
            need(graph.value,'creation')
            tmp.callback(cu,'cuGraphDestroy',graph)
            for cells,args in packs:
                node=P()
                arg=Param(fn.value,510,1,1,128,1,1,0,args,None,None,None)
                cu('cuGraphAddKernelNode_v2',ref(node),graph,ref(nodes[-1]) if nodes else None,S(int(bool(nodes))),ref(arg))
                need(node.value,'add node')
                nodes.append(node)
            added=tick()
            inspect(cu,graph,nodes,fn,self.expected)
            verified=tick()
            cu('cuGraphInstantiateWithFlags',ref(ex),graph,L(0))
            need(ex.value,'instantiation')
            tmp.callback(cu,'cuGraphExecDestroy',ex)
            flags=L(1)
            cu('cuGraphExecGetFlags',ex,ref(flags))
            need(flags.value==0,'flags')
            for node in nodes:
                enabled=U()
                cu('cuGraphNodeGetEnabled',ex,node,ref(enabled))
                need(enabled.value==1,'disabled kernel')
            built=tick()
            owner.callback(self.close,tmp.pop_all())
        self.exe=ex;self.n=len(nodes);self.live=True
        self.stamps=(origin,added,verified,built)
        self.ready=False
    def upload(self):
        need(self.live and not self.ready,'already uploaded')
        self.cu('cuGraphUpload',self.exe,self.stream)
        self.ready=True
    def launch(self):
        need(self.live and self.ready,'not uploaded')
        self.cu('cuGraphLaunch',self.exe,self.stream)
    def close(self,stack):
        self.live=False
        stack.close()
