"""CPU stand-in for the public graph API. Uses no OS GPU objects, network or dynamic libraries."""
from pathlib import Path
from contextlib import ExitStack
import sys,ctypes as c
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan136 as plan,graph136 as d
from graph136 import need,P,S,I,U,L,Param
from types import SimpleNamespace as Box
def put(out,t,v):c.cast(out,c.POINTER(t))[0]=v
def record(out,t):return c.cast(out,c.POINTER(t))[0]
class Driver:
    def __init__(self,mode='',pos=0):
        self.nodes=[];self.rows={};self.edges=[];self.mode=mode;self.pos=pos
        self.live=False;self.exec=False;self.loaded=False;self.count=0;self.closed=[]
        self.kernel=P(0x123456781000);self.stream=P(0x123456789000)
    def __call__(self,f,*args):
        if self.mode==f:raise ValueError('injected '+f)
        return getattr(self,f)(*args)
    def cuFuncGetParamInfo(self,k,i,off,width):
        need(k is self.kernel and not self.live,'signature query')
        z=[0,8,16,24,28,32]
        put(off,S,z[i.value]);put(width,S,z[i.value+1]-z[i.value]+int(self.mode=='width'))
    def cuGraphCreate(self,out,flags):
        need(not self.live and flags.value==0,'creation flags')
        self.live=True;put(out,P,0x211100090)
    def owner(self,g):
        need(g.value==0x211100090 and self.live and not self.exec,'graph handle')
    def owner_ex(self,h):
        need(h.value==0x377700090 and self.exec and self.live,'graphExec handle')
    def cuGraphAddKernelNode_v2(self,out,g,link,num,src):
        self.owner(g)
        j=len(self.nodes)
        need(num.value==int(j>0) and (link is None)==(j==0),'dependency tail')
        node=0xDA0000000+17*j
        if j:
            prev=record(link,P)
            need(prev==self.nodes[-1],'previous handle')
            self.edges.append((prev,node))
        old=record(src,Param)
        need(old.func==self.kernel.value and not old.extra and not old.kern and not old.ctx,'parameter method')
        m=(S,S,S,U,U)
        cells=[t.from_buffer_copy(c.string_at(old.args[i],c.sizeof(t))) for i,t in enumerate(m)]
        ar=(P*5)(*(c.addressof(x) for x in cells))
        kept=Param.from_buffer_copy(old)
        kept.args=ar
        self.nodes.append(node);self.rows[node]=(kept,ar,cells)
        put(out,P,node)
    def cuGraphGetNodes(self,g,items,n):
        self.owner(g)
        if items is not None:
            need(record(n,S)==len(self.nodes),'node capacity')
            items[:]=self.nodes[::-1]
            if self.mode=='different':items[0]=0xabc
        put(n,S,len(self.nodes)+int(self.mode=='nodes'))
    def cuGraphGetEdges_v2(self,g,src,dst,extra,n):
        self.owner(g)
        need(extra is None and (src is None)==(dst is None),'default edges only')
        if src is not None:
            need(record(n,S)==len(self.edges),'edge capacity')
            for i,(a,b) in enumerate(reversed(self.edges)):
                src[i],dst[i]=a,b
            if self.mode=='edge':src[self.pos]=dst[self.pos]
        put(n,S,len(self.edges)+int(self.mode=='edges'))
    def cuGraphNodeGetType(self,node,out):
        put(out,I,int(self.mode=='type' and node.value==self.nodes[self.pos]))
    def cuGraphKernelNodeGetParams_v2(self,node,out):
        params,argv,cells=self.rows[node.value]
        c.memmove(out,c.addressof(params),c.sizeof(params))
        if node.value!=self.nodes[self.pos]:return
        view=c.cast(out,c.POINTER(Param)).contents
        if self.mode.startswith('arg'):
            cells[int(self.mode[-1])].value^=1
        elif self.mode=='null':view.args=d.Args()
        elif self.mode=='extra':view.extra=argv
        elif self.mode=='func':view.func=self.kernel.value+64
        elif self.mode=='block':view.bx=256
        elif self.mode=='grid':view.gx=511
        elif self.mode=='memory':view.shared=1024
    def cuGraphInstantiateWithFlags(self,out,g,flags):
        self.owner(g)
        need(flags.value==0 and len(self.edges)+1==len(self.nodes),'linear graph')
        self.exec=True;put(out,P,0x377700090)
    def cuGraphExecGetFlags(self,ex,out):
        self.owner_ex(ex);put(out,L,int(self.mode=='flags'))
    def cuGraphNodeGetEnabled(self,ex,node,out):
        self.owner_ex(ex)
        put(out,U,int(not(self.mode=='disabled' and node.value==self.nodes[self.pos])))
    def cuGraphUpload(self,ex,s):
        self.owner_ex(ex)
        need(s is self.stream and not self.loaded,'upload order')
        self.loaded=True
    def cuGraphLaunch(self,ex,s):
        self.owner_ex(ex)
        need(s is self.stream and self.loaded,'launch order')
        self.count+=1
        total=0
        for node in self.nodes:
            v=self.rows[node][2]
            need(v[4].value==int(total>0),'resume bit')
            total+=v[3].value
        need(total in (1,32768),'round total')
    def cuGraphExecDestroy(self,h):
        self.owner_ex(h);self.closed.append('exec');self.exec=False
    def cuGraphDestroy(self,g):
        self.owner(g);self.closed.append('graph');self.live=False
    def verify(self):
        need(not self.live and not self.exec and self.closed in ([],['graph'],['exec','graph']),'released in order')
def packs(i,t):
    base=[S(v) for v in (0xa00000000+4096*i,0xb03040000+8192*i,0xce0004000)]
    w=Box(ins={i:[base]})
    official=plan.a.proof.params(w,i,plan.p.sequence(i,plan.tag(t)))
    own=plan.args(i,t,base)
    need(d.validate(official)==d.validate(own),'R105 argument identity')
    return own
