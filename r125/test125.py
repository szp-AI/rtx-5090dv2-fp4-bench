"""Repeatable cross-position swaps that pass three of four controls. CPU data only."""
from pathlib import Path
from itertools import combinations
import sys,math,struct
sys.path.insert(0,str(Path(__file__).resolve().parent))
import arc125 as h
from arc125 import need
def reduce(v):
    while len(v)>1:
        v=[struct.unpack('<f',struct.pack('<f',a+b))[0] for a,b in zip(v[::2],v[1::2],strict=True)]
    return v[0]
def examples():
    row=h.axis('row');col=h.axis('col')
    def point(tile,r,c):
        a=row[(tile%17)*128+r];b=col[(tile//17)*64+c]
        return [math.ldexp(v,e) for v,e in [(a[0],a[2]),(a[1],-a[2]),(b[0],b[2]),(b[1],-b[2])]]
    total=0
    for coord in range(4):
        n=128 if coord<2 else 64
        def read(i):
            return point(0,i if coord<2 else 0,0 if coord<2 else i)
        for i in range(1,n-1):
            left,p,right=read(i-1),read(i),read(i+1)
            if [k for k in range(4) if left[k]+right[k]!=2*p[k]]==[coord]:break
        else:raise ValueError('no three-coordinate counterexample')
        for s in (4,8,16,32):
            height=65536//s
            for k,l in combinations(range(s),2):
                mismatched=[]
                for j in range(4):
                    v=[height*p[j]]*s
                    v[k]=height*left[j];v[l]=height*right[j]
                    if reduce(v)!=65536*p[j]:mismatched.append(j)
                need(mismatched==[coord],'lost coordinate')
                total+=1
        print('Only component',coord,'detects two changes around index',i)
    need(total==2600,'cases')
    print('Three controls tied and all four discriminated',total)
def faults():
    import pack125 as p
    n=0
    def reject(fn):
        nonlocal n
        try:fn()
        except ValueError:n+=1;return
        raise AssertionError('accepted invalid control')
    for z in (0,1,2,3,5,31,True,4.0):reject(lambda:h.parameters(z))
    for z in ('',0,'column'):reject(lambda:h.axis(z))
    for k in range(4):
        reject(lambda:p.make(k+4))
        buf=p.make(k)
        (x,d),short,long=buf
        def bit(arr,index,mask):
            arr.flags.writeable=True
            try:
                v=arr.view('<u4')
                before=int(v[index])
                v[index]=before^mask
                reject(lambda:p.verify(k,buf))
            finally:
                v[index]=before;arr.flags.writeable=False
        bit(d,(0,8),0x01010101);bit(d,(509,7),1)
        bit(x,(0,0,0,0,0),8);bit(x,(509,0,8,0,0),8)
        bit(x,(1,1,0,0,0),1);bit(x,(3,2,15,3,3),4)
        bit(short,(0,0,0),1);bit(long,(509,127,63),1)
        p.verify(k,buf)
    print('Rejected controls',n)
if __name__=='__main__':
    examples()
    if len(sys.argv)>1:
        need(sys.argv[1:]==['--faults'],'command')
        faults()
