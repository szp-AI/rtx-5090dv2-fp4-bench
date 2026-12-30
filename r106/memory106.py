"""Run real host packing and dispatch against in-memory matrices. No profiling or CUDA calls."""
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan106 as p,run106 as r,study106 as g,proof105 as v,memory105
from plan106 import need
def replay():
    spec=p.schema()
    inputs=v.inputs_for(p.val.schema())
    class Controlled(memory105.Memory):
        def __init__(self):
            super().__init__(spec,inputs)
            self.gold=[values[1 if i==0 else 2].reshape(-1).view('<u4') for i,values in enumerate(inputs[1])]
            self.interval=False
            self.profiled=False
            self.intervals=[]
        def push(self):
            need(not self.interval and not self.seen,'start range')
            self.interval=True
        def pop(self):
            need(self.interval and not self.seen,'end range')
            self.intervals.append(len(self.record))
            self.interval=False
        def cu(self,key,*args):
            if key in ('cuEventRecord','cuLaunchKernel','cuStreamSynchronize') and (self.seen or key!='cuStreamSynchronize'):
                need(self.profiled==self.interval,'inside range')
            elif key in ('cuMemcpyDtoH_v2','cuMemsetD8Async'):need(not self.interval,'outside range')
            super().cu(key,*args)
            if key=='cuLaunchKernel' and self.fault=='sticky':self.bank[-1]=0x97
    work=Controlled()
    real=v.params
    def arguments(w,i,items):
        a=real(w,i,items)
        w.slots={memory105.c.addressof(x):x for cells,_ in a for x in cells}
        return a
    doc=dict(rows=[])
    with patch.object(v,'params',arguments):
        prev=0
        ranges=[]
        for phase,i in (('layout',0),('warm',1),('plain',3),('draw',8),('profiled',5)):
            for slot,tag in enumerate(p.TAGS):
                work.profiled=phase=='profiled'
                extra=(work.push,work.pop) if work.profiled else ()
                label=(phase,i,slot,tag)
                work.record.clear()
                r.launch(work,doc,*label,*extra)
                prev=g.check_row(doc['rows'][-1],label,spec,prev)
                need(work.record==p.sequence(i,tag),'chain arguments')
                if extra:ranges.append(len(work.record))
        need(work.intervals==ranges and len(ranges)==10 and max(ranges)==64,'grouped calls')
        # A repeated single-bit fault cancels across an even number of kernels.
        # Demonstrate the limit of final-only detection, then exercise one
        # separate R105 observation after the very first affected segment.
        work.record.clear();work.fault='padding'
        r.launch(work,doc,'profiled',3,1,'c24',work.push,work.pop)
        need(len(work.record)==24 and work.bank[-1]==0x96,'restored guard')
        doc['rows'].pop()
        work.profiled=False;work.record.clear()
        row=next(x for x in p.val.schema()['cases'] if x[0]=='mixed' and x[4]=='c24')
        try:v.one(work,p.val.schema(),inputs,None,row)
        except ValueError as e:need(str(e)=='guard words','prefix check')
        else:raise AssertionError('prefix missed')
        work.profiled=True
        for fault,tag in [('reset','c24'),('sticky','c24'),('padding','c31')]:
            work.record.clear();work.fault=fault
            try:r.launch(work,doc,'profiled',3,1,tag,work.push,work.pop)
            except ValueError as e:need(str(e) in ('bounds','result'),'fault')
            else:raise AssertionError(fault)
        need(not work.interval,'closed')
    print('Demonstrated restored fault on 24 calls. First prefix and three surviving faults detected.')
    print('In-memory chain checks',len(doc['rows']),sum(x['launches'] for x in doc['rows']),ranges)
if __name__=='__main__':replay()