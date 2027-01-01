"""Exercise core126.profile and the actual run96.plans call on the CPU.
Synthetic control flow only. Never establish a context, create a receipt or touch a marker.
"""
from pathlib import Path
from contextlib import ExitStack,redirect_stdout
from unittest.mock import patch
from types import SimpleNamespace as Box
from io import StringIO
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import core126 as core
from parents126 import need

def execute(limit=31,broken=False):
    seen=[];handle=object();target=object();ptr=object();image=object()
    report={'proof_capacity':[7],'groups':[],'rows':[]}
    mode=core.runner.MODES[1]
    tags=tuple(core.p.TAGS)*2
    item={'mode':mode,'index':7,'tags':tags}
    spec={'arms':{},'order':[item]}
    setup=Box(q=Box(SYS=Path('.')))
    def api(what,params):
        seen.append(what)
        if what=='ProfilerGetCounterAvailability':
            if len(params)==4:need(params[2:]==(limit,ptr),'availability output')
            return Box(f1=limit)
    def device(dll,op,arg):
        need(dll is handle and op=='cuInit'and arg==0,'loader')
    def receiver(stack,watch,doc,arms,images,rows,epoch,k):
        need(watch is setup and doc is report and k=='trial','receiver')
        doc['device_capacity']=[7]
        def use(op,ref):
            need(op=='cuCtxGetCurrent','context');ref.value=1
        return Box(cu=use,finish=lambda:target)
    def configure(fn,ctx,src,cols):
        need(fn is api and isinstance(ctx,ExitStack) and src is ptr,'device profiler input')
        need(cols==core.runner.columns(mode),'metrics selection')
        seen.append('configure')
        return None,cols,b'' if broken else bytes(17)
    def timing(w,doc):
        need(doc['device_sizes']=={mode:17} and doc['availability_bytes']==limit,'size before timing')
        seen.append('timing')
    def launch(w,doc,phase,index,slot,tag,push,pop):
        need(phase=='profiled'and index==7 and slot==len(doc['rows']) and tag==tags[slot],'schedule')
        doc['rows'].append((index,slot,tag))
    def capture(fn,ctx,im,cols,order,call,after,once):
        need(fn is api and im is image and ctx.value==1 and once,'capture')
        for triple in order:call(*triple)
        after();seen.append('capture')
        return {'ms':[3]}
    def counters(g,d,rows):
        need(g is item and len(rows)==16 and d=={'event_ns':[3]},'check group')
        seen.append('counters')
    m=Box(check=device,Empty=0,Availability=1,param=lambda *x:x,P=Box,ref=lambda ctx:ctx,
          buf=lambda _:image,ptr=lambda obj:ptr if obj is image else None,configure=configure,capture=capture)
    args={'profiler':(m,api,None),'plan':{'trial':spec},'images':{},'rows':{'trial':[]}}
    with ExitStack() as f:
        for obj,key,stub in [(core,'c',Box(WinDLL=lambda _:handle)),(core,'Receiver',receiver),
             (core.p,'capacity',lambda x,y:need(x is spec and y==[7],'capacity')),
             (core.runner,'timing',timing),(core.runner,'launch',launch),(core.study,'counters',counters)]:
            f.enter_context(patch.object(obj,key,stub))
        f.enter_context(redirect_stdout(StringIO()))
        try:
            with ExitStack() as stack:result=core.profile(stack,setup,None,report,args,'trial')
        finally:
            need(seen[-1]=='ProfilerDeInitialize','profiler cleanup')
    need(result is target and len(report['groups'])==1 and
         seen==['ProfilerInitialize','ProfilerGetCounterAvailability','ProfilerGetCounterAvailability',
                'configure','timing','capture','counters','ProfilerDeInitialize'],'dispatch')
    return len(report['rows'])

def test():
    need(execute()==16,'positive route')
    for size,bad,why in [(0,False,'availability size'),(2**24,False,'availability size'),(4,True,'metrics')]:
        try:execute(size,bad)
        except ValueError as exc:
            need(str(exc)==why,'unexpected failure')
            continue
        raise ValueError('fault accepted')
    print('CPU profile path: 16 synthetic calls, 3 failures rejected, cleanup verified')
if __name__=='__main__':test()
