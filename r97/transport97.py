"""Offline transport rehearsal for the actual argument binding and checks.
The stand-in copies expected arrays. It never executes a matrix instruction.
"""
from pathlib import Path
from time import perf_counter_ns
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import ExitStack
import ctypes as c,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan97 as p,run97,study97
from plan97 import need,digest
sys.path.insert(0,str(p.ROOT/'r61'))
import device as dev
def rehearsal():
    import numpy as np
    q=p.schema()
    cases=p.acquire(q)
    order=list(p.order(q))
    simulated={}
    ptrmap={}
    log=[]
    def alloc(size):
        a=np.zeros(size,'u1')
        simulated[a.ctypes.data]=a
        return dev.U(a.ctypes.data)
    def call(name,*args):
        if name=='cuMemcpyHtoD_v2':
            target,x,n=args
            index=len(ptrmap)
            j,side=divmod(index,2)
            source=cases[j][0][side]
            dest=simulated[target.value]
            need(n.value==source.nbytes==dest.size and source.ctypes.data==x.value,'input binding')
            dest[:]=source.view('u1').reshape(-1)
            ptrmap[target.value]=index
        elif name=='cuMemcpyDtoH_v2':
            dst,src,n=args
            a=simulated[src.value]
            need(n.value in (a.size,dev.STRIDE) and n.value<=a.size,'length')
            # The destination belongs to the trusted test harness.
            c.memmove(dst,a.ctypes.data,n.value)
        elif name=='cuMemsetD8Async':
            dest,v,n,_=args
            need(v==0x96 and n.value==dev.STRIDE,'fill')
            simulated[dest.value][:n.value]=v
        elif name=='cuOccupancyMaxActiveBlocksPerMultiprocessor':
            count,tag,n,_=args
            g,u=q['identity'][tag][:2]
            c.cast(count,c.POINTER(dev.I))[0]=g*u//(170*n)
        elif name=='cuLaunchKernel':
            tag,g,y,z,n,v,u,shared,stream,argv,extra=args
            a,b,o=[dev.U.from_address(argv[k]).value for k in range(3)]
            length=dev.J.from_address(argv[3]).value
            phase,index,j,key,grid,nt,t,h=order[len(log)]
            need([tag,g,n,y,z,v,u,shared,extra,length]==[key,grid,nt,1,1,1,1,0,None,t],'parameter mismatch')
            need((ptrmap[a],ptrmap[b])==(2*index,2*index+1),'wrong source')
            dst=simulated[o-dev.PAD]
            gold=cases[index][1+(length>1)]
            dst[dev.PAD:dev.STRIDE-dev.PAD]=gold.view('u1').reshape(-1)
            log.append((tag,g,n,length))
        elif name=='cuEventElapsedTime':c.cast(args[0],c.POINTER(dev.F))[0]=0.002
        else:need(name in ('cuEventRecord','cuStreamSynchronize'),'unexpected driver command')
    def fake(stack,arms,images,home):
        caps={k:v['grid']//170 for k,v in arms.items()}
        return call,None,None,None,{k:k for k in arms},caps,alloc
    doc=dict(rows=[],input_readback=[])
    clock=SimpleNamespace(guard=lambda *args:None,q=SimpleNamespace(SYS=None),t0=perf_counter_ns())
    with patch.object(dev,'card',fake),ExitStack() as stack:
        run97.execute(stack,clock,q,None,cases,doc)
    study97.check_rows(q,doc)
    need(len(log)==864 and len(ptrmap)==32,'incomplete')
    print('CPU transport rehearsal only',len(log),'launch argument sets and',len(ptrmap),'input buffers')
if __name__=='__main__':rehearsal()
