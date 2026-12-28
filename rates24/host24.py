"""Host-only R61 ABI test. No construction of a device or loading a CUBIN.

Exercise the first appearance of each input/label pair. All CUDA calls
go to a local in-memory substitute. No device timing or output is inferred.
"""
import argparse
import ctypes
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from layout24 import need, WORDS
import design24, oracle24
import numpy as np


def test(root,ref):
    arms=design24.choices(root)
    jobs=design24.design(root)
    report,buffers=oracle24.controls(root,ref)
    need(report==json.loads(design24.read(HERE/'oracle.json',design24.ORACLE)),'CPU inputs')
    sys.path.insert(0,str(root/'occupancy'))
    import residency
    residency.checks(root)
    import device
    need(Path(device.__file__).resolve()==root/'r61'/'device.py','R61 source')
    w=object.__new__(device.Work)
    w.np=np
    w.host=np.empty(device.STRIDE,'u1')
    w.out=device.U(1)
    w.stream,w.start,w.stop=object(),object(),object()
    w.gold=[y.view('<u4').reshape(-1) for _,y,_ in buffers]
    w.arms=arms
    tokens={v['image']:object() for v in arms.values()}
    need(len(tokens)==3,'function count')
    w.fs={tag:tokens[a['image']] for tag,a in arms.items()}
    w.ins=[[[device.U(2*i+2),device.U(2*i+3),
             device.U(1+device.PAD+j*device.STRIDE),device.J(n)]
             for j in range(4)] for i,(_,_,n) in enumerate(buffers)]
    actions=[]
    w.watch=SimpleNamespace(t0=perf_counter_ns(),guard=lambda:actions.append('check'))
    def fake(name,*args):
        actions.append(name)
        if name=='cuLaunchKernel':
            expected=(510,128) if key=='q0' else (1360//int(key[1]),32*int(key[1]))
            need(args[0] is tokens[arms[key]['image']] and
                 args[1:8]==(expected[0],1,1,expected[1],1,1,0) and
                 args[8] is w.stream and args[10] is None,'shape or function')
            argv=args[9]
            values=[ctypes.cast(ptr,ctypes.POINTER(typ))[0]
                    for ptr,typ in zip(argv,(device.U,device.U,device.U,device.J),strict=True)]
            need(values==[2*i+2,2*i+3,device.PAD+1,1 if i==0 else 32768],'input or rounds')
        if name=='cuEventElapsedTime':
            ctypes.cast(args[0],ctypes.POINTER(device.F))[0]=30.
        if name=='cuMemcpyDtoH_v2':
            need(tuple(v.value for v in args)==(w.host.ctypes.data,1,16_744_448),'copy shape')
            w.host.fill(0x96)
            w.host[device.PAD:-device.PAD].view('<u4')[:]=w.gold[i]
            if damage is not None:
                w.host[damage]^=1
    w.cu=fake
    done=set()
    damage=None
    for item in jobs:
        phase,i,side,key,n=item
        if (i,key) in done:
            continue
        actions.clear()
        result=w.run(*item)
        need(actions==['check','cuMemsetD8Async','cuStreamSynchronize','cuEventRecord',
                       'cuLaunchKernel','cuEventRecord','cuStreamSynchronize',
                       'cuEventElapsedTime','check','cuMemcpyDtoH_v2'],'call order')
        need(result['words']==WORDS and result['boundaries'] and not result['errors'],'checks')
        done.add((i,key))
    need(done=={(i,tag) for i in range(9) for tag in arms},'input/label matrix')
    for damage in (0,-1,device.PAD,-device.PAD-1):
        try:
            w.run(*item)
        except ValueError as exc:
            need(str(exc)==('boundary' if damage in (0,-1) else 'FP32 result'),'wrong failure')
        else:
            raise AssertionError('missed corruption')
    print('CPU substitute only.',len(done),'input/label pairs,',WORDS*len(done),
          'words including repeats, four corruptions rejected.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('reference',type=Path)
    a=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    test(a.root.resolve(),a.reference.resolve())
