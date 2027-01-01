"""Per-return CPU initialization around the unchanged finite batch primitive.
Does not issue any new GPU call. The original full comparison remains mandatory.
"""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
PUB=HERE if (HERE/'stream_protocol.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(PUB)]
from stream_protocol import need,sha,encode,WORDS
PAD=16384
STRIDE=4*WORDS+2*PAD
SENTINEL=0x96
WORD=SENTINEL*0x01010101
def inspect(frames):
    import numpy as np
    need(len(frames) in (8,28),'holdout frames')
    for _,out,_ in frames:
        need(out.nbytes==4*WORDS and out.flags.c_contiguous and not out.flags.writeable,'output reference')
        need(not np.any(out.view('<u4')==WORD),'device fill equals a full result word')
    return len(frames)*WORDS
def init(np,host,gold):
    need(host.dtype==np.dtype('u1') and host.shape==(STRIDE,) and host.flags.c_contiguous and
         gold.dtype==np.dtype('<u4') and gold.shape==(WORDS,) and gold.flags.c_contiguous and
         not gold.flags.writeable and not np.shares_memory(host,gold),'separate byte arrays')
    need(host.flags.writeable and gold.nbytes==STRIDE-2*PAD and gold.nbytes%8==0,'fixed return size')
    host[:PAD].fill(255-SENTINEL);host[-PAD:].fill(255-SENTINEL)
    # R138's 64-bit XOR, specialized to the fixed even number of FP32 words.
    source=gold.view('<u8')
    target=host[PAD:-PAD].view('<u8')
    np.bitwise_xor(source,np.uint64(2**64-1),out=target)
def layout(seq):
    return [[i,row[1],j]for i,row in enumerate(seq)for j in range(row[4])]
def receipt(events):
    return dict(schema='host-invert-1',jobs=len(events),bytes=len(events)*STRIDE,
                trace=sha(encode(events)),additional_device_calls=0)
class Return:
    def __init__(self,task,trace,ordinal,index,count):
        self.task=task;self.call=task.cu;self.log=trace
        self.ordinal=ordinal;self.index=index;self.count=count
        self.slot=0;self.cleared=False
    def __call__(self,name,*args):
        if name=='cuMemsetD8Async':
            out,byte,n,stream=args
            need(not self.cleared and out is self.task.out and byte==SENTINEL and
                 n.value==STRIDE*self.count and stream is self.task.stream,'batch fill')
            result=self.call(name,*args)
            self.cleared=True
            return result
        if name!='cuMemcpyDtoH_v2':return self.call(name,*args)
        h=self.task.host
        need(self.cleared and self.slot<self.count and
             [p.value for p in args]==[h.ctypes.data,self.task.out.value+self.slot*STRIDE,STRIDE],
             'full readback in order')
        init(self.task.np,h,self.task.gold[self.index])
        result=self.call(name,*args)
        self.log.append([self.ordinal,self.index,self.slot])
        self.slot+=1
        return result
def batch(original,device,task,j,row,trace):
    need(device.PAD==PAD and device.STRIDE==STRIDE,'transfer width')
    transport=Return(task,trace,j,row[1],row[4])
    task.cu=transport
    try:
        result=original(device,task,j,*row)
        need(transport.cleared and transport.slot==row[4],'missing transfer')
        return result
    finally:
        task.cu=transport.call
