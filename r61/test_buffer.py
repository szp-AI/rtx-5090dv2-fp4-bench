"""Exercise the exact output offsets and poison checks with a small host array.
Only the driver entry points and local array dimensions are replaced for this test.
No CUDA library, device measurement or output file is used.
"""
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
from types import SimpleNamespace
import sys,json,ctypes as c
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import protocol as p,device as d
from protocol import need
N=1024
G=256
S=2*G+N*4
class Heap:
    def __init__(self,expected,defect,full):
        self.expected=expected;self.defect=defect
        self.cells={};self.outputs=[];self.touched=[];self.seq=[]
        self.n=p.FULL if full else 1
        self.balance=0
    def card(self,es,arms,images,sysdir):
        def alloc(n):
            base=(len(self.cells)+1)<<24
            self.cells[base]=np.full(n,0x51,'u1')
            if len(self.cells)==1:self.base=base
            es.callback(self.release,base)
            self.balance+=n
            return d.U(base)
        return self.call,101,201,202,{'q0':555},{'q0':3},alloc
    def release(self,key):
        self.balance-=len(self.cells.pop(key))
    def call(self,name,*a):
        self.seq.append(name)
        if name=='cuMemcpyHtoD_v2':
            dest,src,n=a
            need(n.value==self.cells[dest.value].size==128,'input shape')
            self.cells[dest.value][:]=np.frombuffer(c.string_at(src,n.value),dtype='u1')
        elif name=='cuMemcpyDtoH_v2':
            dest,src,n=a
            if src.value<self.base+4*S:
                off=src.value-self.base
                need(off%S==0 and n.value==S and 0<=off<=3*S,'output copy')
                part=self.cells[self.base][off:off+S]
                self.touched.append(off//S)
            else:
                part=self.cells[src.value]
                need(len(part)==n.value==128,'input copy')
                if self.defect=='upload':part[-1]^=1
            # Destination is the contiguous host array allocated by Work.
            c.memmove(dest,int(part.ctypes.data),len(part))
        elif name=='cuMemsetD8Async':
            dest,value,n,stream=a
            need(dest.value==self.base and stream==101 and value==0x96 and n.value in [S,S*4],'fill')
            self.cells[self.base][:n.value]=value
        elif name=='cuLaunchKernel':
            need(a[:9]==(555,510,1,1,128,1,1,0,101) and a[-1] is None,'shape')
            argv=a[-2]
            def arg(i,kind=d.U):
                return c.cast(argv[i],c.POINTER(kind)).contents.value
            i=len(self.outputs);dst=arg(2)
            need(arg(0)!=arg(1) and arg(0) in self.cells and arg(1) in self.cells,'operands')
            need(dst==self.base+G+S*i and arg(3,d.J)==self.n,'parameters')
            self.outputs.append(dst)
            lane=self.cells[self.base][i*S:(i+1)*S]
            need(np.all(lane==0x96),'stale output')
            if self.defect==('omit',i):return
            lane[G:-G]=self.expected.view('u1')
            for where,offset in [('front',0),('left',G-1),('first',G),('middle',S//2),
                                 ('last',-G-1),('right',-G),('back',-1)]:
                if self.defect==(where,i):lane[offset]^=1
        elif name=='cuEventElapsedTime':
            c.cast(a[0],c.POINTER(d.F)).contents.value=0.01
        else:need(name in ('cuEventRecord','cuStreamSynchronize'),'unexpected call')
def one(count,full,defect):
    y=np.arange(N,dtype='<u4')*1907
    ab=(np.arange(128,dtype='u1'),np.arange(1,129,dtype='u1'))
    heap=Heap(y,defect,full)
    buffers=[(ab,y,1)]
    if full:buffers.append((ab,y,p.FULL))
    v=SimpleNamespace(q=SimpleNamespace(SYS=None),t0=d.clock(),guard=lambda *a:None)
    try:
        with patch.object(d,'card',heap.card),ExitStack() as es:
            w=d.Work(es,v,{},dict(q0=dict(nt=128,grid=510)),{},buffers)
            row=w.run('mock',int(full),0,'q0_repeat',count)
            need(row['words']==N*count and row['boundaries'] and row['errors']==0,'return')
            need(heap.touched==list(range(count)) and len(set(heap.outputs))==count,'readback')
            data=heap.seq[heap.seq.index('cuMemsetD8Async'):]
            need(data==['cuMemsetD8Async','cuStreamSynchronize','cuEventRecord']+['cuLaunchKernel']*count+
                ['cuEventRecord','cuStreamSynchronize','cuEventElapsedTime']+['cuMemcpyDtoH_v2']*count,'timing')
    except ValueError as e:
        need(defect is not None,'failed control')
        err='upload' if defect=='upload' else 'FP32 result' if defect[0] in ('first','last','middle','omit') else 'boundary'
        need(str(e)==err,'wrong rejection '+str(e))
    else:need(defect is None,'missed defect')
    finally:need(not heap.cells and heap.balance==0,'release')
def main():
    need(d.STRIDE==16744448 and d.PAD==16384 and p.WORDS==4177920,'full geometry')
    with patch.object(d,'STRIDE',S),patch.object(d,'PAD',G),patch.object(p,'WORDS',N):
        one(1,False,None);one(1,True,None);one(4,True,None);one(4,True,'upload')
        for i in range(4):
            for k in ['front','left','first','middle','last','right','back','omit']:
                one(4,True,(k,i))
    print(json.dumps(dict(host_simulation=True,device_run=False,valid=3,corruptions=33)))
if __name__=='__main__':main()
