"""Run the actual dispatch functions against typed CPU arrays and restored errors."""
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
import ctypes as c,sys,json
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan113 as p,run113 as r,return113 as b,study113 as g
from plan113 import need,enc,taps as t
import memory105 as old,device as u,proof105
def source(folder):
    spec=p.schema()
    data=json.loads((p.ROOT/'r95/inputs95.json').read_bytes())['data']
    seen,inputs=p.scales.p.numeric95.build(folder,data['seeds'],False)
    need(enc(data)==enc(seen),'data')
    inputs[0]=p.scales.p.probe.acquire()
    refs=b.references(inputs)
    return spec,inputs,refs
class Host(old.Memory):
    def __init__(self,spec,arrays):
        x=[(ab,y.view('<f4')/np.float32(n),y) for ab,y,n in arrays]
        super().__init__(spec,(None,x,{}))
        self.out.value=0x10000000
        for row in self.ins:row[0][2].value=self.out.value+u.PAD
        self.gold=[y.view('<u4').reshape(-1) for _,y,n in arrays]
        self.inside=False
        self.profile=False
        self.closed=False
        self.buffer=np.empty(b.RETAIN,'u1')
        self.offsets=[];self.anchor=0
    def push(self):
        need(self.profile and not self.inside and not self.seen,'push')
        self.inside=True
    def pop(self):
        need(self.profile and self.inside and not self.seen,'pop')
        self.inside=False
    def cu(self,key,*args):
        if key=='cuMemAllocHost_v2':
            ptr,size=args
            need(size.value==b.RETAIN,'allocation')
            ptr._obj.value=self.buffer.ctypes.data
            return
        if key=='cuMemFreeHost':
            need(args[0].value==self.buffer.ctypes.data and not self.seen and not self.closed,'free')
            self.closed=True
            return
        if key in ('cuMemcpyDtoHAsync_v2','cuLaunchKernel','cuEventRecord'):
            need(self.inside==self.profile,'range')
        if key=='cuMemcpyDtoHAsync_v2':
            dst,src,n,stream=args;size=n.value
            a=src.value-self.out.value;q=dst.value-self.buffer.ctypes.data
            need(self.seen and stream==self.stream and not self.closed,'copy outside event')
            need(0<=a<a+size<=u.STRIDE and t.PAD<=q<q+size<=b.RETAIN-t.PAD,'copy bounds')
            self.offsets.append([len(self.record)-1,a,q-t.PAD,size])
            if self.fault=='late':return
            if self.fault=='missing' and len(self.offsets)==1:size-=1
            self.buffer[q:q+size]=self.bank[a:a+size]
            return
        if key=='cuLaunchKernel' and len(self.record)==1 and self.fault in ('hit','miss','restored'):
            self.bank[self.anchor]^=1
        super().cu(key,*args)
        if key=='cuLaunchKernel' and len(self.record)==1 and self.fault in ('hit','miss','restored'):
            self.bank[self.anchor]^=1
        if key=='cuEventRecord' and not self.seen:
            if self.fault=='late':
                for _,off,pos,n in self.offsets:
                    self.buffer[pos+t.PAD:pos+t.PAD+n]=self.bank[off:off+n]
            if self.fault=='host':self.buffer[0]^=1
def verify(folder):
    spec,arrays,refs=source(folder)
    w=Host(spec,arrays);orig=proof105.params
    def args(work,i,items):
        a=orig(work,i,items)
        w.slots={c.addressof(x):x for cells,_ in a for x in cells}
        return a
    output={'rows':[]}
    def test(phase,index,slot,tag,mode=None):
        w.offsets.clear();w.record.clear();w.profile=phase=='profiled'
        w.anchor=0 if mode=='restored' else u.PAD+(mode=='miss')*t.UNIT
        w.fault=mode
        more=(w.push,w.pop) if w.profile else ()
        params=(phase,index,slot,tag)
        k=len(output['rows'])
        r.launch(w,output,*params,*more)
        need(len(output['rows'])==k+1 and not w.seen and not w.inside,'finished')
        row=output['rows'][-1];g.check_row(row,params,spec,0)
        need(w.record==p.sequence(index,tag),'same calls')
        sequence=t.schedule(p.FOLD[tag],(index-3)%30) if index and tag in p.FOLD else []
        need(w.offsets==sequence,'source and destination coverage')
        if mode:output['rows'].pop()
    with ExitStack() as scope:
        scope.enter_context(patch.object(proof105,'params',args))
        b.program(w,scope,refs)
        for i in range(9):
            phase='layout' if not i else 'warm' if i<3 else 'plain' if i<5 else 'draw' if i<7 else 'profiled'
            for slot,tag in enumerate(p.TAGS):test(phase,i,slot,tag)
        for mode,want in [('missing','partial result or guard'),('restored','partial result or guard'),
             ('hit','partial result or guard'),('host','host guards'),('late','partial result or guard'),
             ('reset','result'),('padding','bounds')]:
            try:test('plain',3,0,'tap6',mode)
            except ValueError as e:need(str(e)==want,'wrong rejection '+str(e))
            else:raise ValueError('missed '+mode)
        # The neighboring strip is not checked at step one. The corruption recovers by step two.
        test('plain',3,0,'tap6','miss')
        test('plain',3,0,'c31','restored')
    need(w.closed and w.checks>=2*len(output['rows']),'cleanup')
    rows=output['rows']
    need(len(rows)==72 and sum(x['copied'] for x in rows)==1368391680,'all inputs')
    print('CPU only',len(rows),sum(x['launches'] for x in rows),sum(x['reads'] for x in rows),
       sum(x['copied'] for x in rows),'seven rejections and two predicted misses')
if __name__=='__main__':
    need(len(sys.argv)==2,'reference folder');verify(Path(sys.argv[1]))
