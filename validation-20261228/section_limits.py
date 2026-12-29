"""Finite stages for matched exposures longer than the original screening calls.

The old 100 s and 160 s screens keep their own ceilings. New drivers budget
the same or shorter time per section PLUS an absolute limit for a full phase.
All reported timestamps are relative to the same unshifted observation origin.
"""
from stream_protocol import NS,need,number,WORDS
from time import perf_counter_ns as clock
import ctypes as c
FP_BLOCK=512
FP_LIMIT=100*NS
K_LIMIT=120*NS
GLOBAL=870*NS
def check_time(start,end,cap):
    need(number(start) and number(end) and start<=end<GLOBAL and end-start<cap,'section deadline')
def matrix(trial):
    class FixedSections(trial.Benchmark):
        def begin_section(self):
            self.section_start=clock()-self.watch.t0
            check_time(self.section_start,self.section_start,K_LIMIT)
        def check_section(self):
            check_time(self.section_start,clock()-self.watch.t0,K_LIMIT)
        def guard(self):
            self.check_section()
            z=self.watch.guard()
            if z is None:z=self.watch.power()
            need(z['C']<63 and z['limit']==z['enforced']==400 and not z['flags']&232,'health')
            self.check_section()
            return [z[k] for k in ['W','C','clock','util','flags','limit']]
    return FixedSections
def fp_batch(device,task,ordinal,mode,index,side,tag,count):
    """R61 measurement with an additional 512-batch subwindow and fixed total bound."""
    need(0<=index<len(task.gold) and count in (1,4) and number(ordinal),'batch')
    key=device.p.actual(tag)
    fn=task.fs[key];g=task.arms[key]
    z=task.watch.t0;cu=task.cu;stream=task.stream
    PAD=device.PAD;STRIDE=device.STRIDE
    need(device.p.WORDS==WORDS and STRIDE==PAD*2+WORDS*4 and
         len(task.ins[index])==4 and PAD>=16384,'output geometry')
    include_start=clock()-z
    if ordinal%FP_BLOCK==0:task.section_start=include_start
    check_time(task.section_start,include_start,FP_LIMIT)
    task.watch.guard()
    argv=[(device.P*4)(*(c.addressof(v) for v in args)) for args in task.ins[index]]
    cu('cuMemsetD8Async',task.out,0x96,device.U(count*STRIDE),stream)
    cu('cuStreamSynchronize',stream)
    begin=clock()-z
    check_time(task.section_start,begin,FP_LIMIT)
    cu('cuEventRecord',task.start,stream)
    for j in range(count):
        cu('cuLaunchKernel',fn,g['grid'],1,1,g['nt'],1,1,0,stream,argv[j],None)
    cu('cuEventRecord',task.stop,stream)
    cu('cuStreamSynchronize',stream)
    end=clock()-z
    ms=device.F();cu('cuEventElapsedTime',device.ref(ms),task.start,task.stop)
    event=round(ms.value*1e6)
    need(0<event<1_200_000_000 and 0<end-begin<1_400_000_000,'timing')
    task.watch.guard()
    a=task.host
    for i in range(count):
        cu('cuMemcpyDtoH_v2',device.P(a.ctypes.data),device.U(task.out.value+STRIDE*i),device.U(STRIDE))
        need((a[:PAD]==0x96).all() and (a[-PAD:]==0x96).all(),'boundary')
        need(task.np.array_equal(a[PAD:-PAD].view('<u4'),task.gold[index]),'FP32 result')
    checked=clock()-z
    check_time(task.section_start,checked,FP_LIMIT)
    return dict(phase=mode,index=index,side=side,tag=tag,count=count,include_start=include_start,
        begin_ns=begin,end_ns=end,checked_ns=checked,event_ns=event,wall_ns=end-begin,
        words=WORDS*count,errors=0,boundaries=True)

