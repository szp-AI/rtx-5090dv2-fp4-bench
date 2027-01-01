"""Mutation tests of the scheduled spans. The native CPU consumer is optional."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import reads128 as r
from reads128 import need,offsets,marker,bind,decode,build,PAGE,PAD,B,UNIT,size
def reject(fn,*args):
    try:fn(*args)
    except ValueError:return 1
    raise ValueError('mutation not rejected')
def geometry():
    lo=2**34;hi=2**40
    count=0
    for i in range(360):
        rows=bind(i,lo,hi)
        decode(i,lo,hi,rows)
        take=lambda:decode(i,lo,hi,rows)
        for j,k in [(0,0),(1,1),(14,2),(29,-1)]:
            for word in rows[j][k]:
                n=word.value;word.value=n+1
                try:count+=reject(take)
                finally:word.value=n
        count+=reject(decode,i,lo,hi,rows[:-1])
        count+=reject(decode,i,lo,hi,rows[1:]+rows[:1])
        count+=reject(decode,i+6,lo,hi,rows)
        count+=reject(decode,i,lo,hi,rows[:-2]+(rows[-2][:-1],()))
    for invalid in [-1,2**53,None,True,0.5]:
        count+=reject(offsets,invalid)+reject(marker,invalid)
    for bad in [1,0,3.5,2**63-16]:
        count+=reject(bind,1,bad,hi)+reject(bind,1,hi,bad)
    hosts=[lo+n*2**26 for n in range(6)]
    devices=[hi+n*2**25 for n in range(6)]
    count+=reject(build,hosts[:4],devices)
    count+=reject(build,hosts,devices[:5]+[devices[4]+B])
    count+=reject(build,hosts[:5]+[hosts[4]+PAGE-16],devices)
    print('CPU offsets, rejected',count)
def consumer(path,hashcode):
    import numpy as np
    import consume128 as v
    reader=v.Consumer(path,hashcode)
    vals=np.array(v.a.plan()['possible_final'],dtype='<f4')
    j=np.arange(B//4,dtype=np.int32)
    ref=vals[(j+j//(UNIT//4))%len(vals)]
    need(len(set(ref.reshape(30,-1)[:,0].tolist()))==30,'strip signatures')
    page=np.empty(PAGE,dtype='u1')
    v.initialize(page);errors=0;valid=0
    for i in range(24):
        v.materialize(page,ref,i)
        secure=page.copy()
        reader.consume(page,ref,i,marker(i))
        need(v.preamble(page),'reset');valid+=1
        # Only exercise the CPU function on disjoint, fully allocated buffers.
        def check(raw,step=i):
            return reader.fn(raw.ctypes.data,raw.nbytes,ref.ctypes.data,len(ref),step,marker(step))
        spots=[0,PAD-1,PAGE-PAD,PAGE-1,PAD,2*PAD-1,3*PAD-1,3*PAD,3*PAD+3,PAD+size(i)-1]
        if len(offsets(i))==1:spots.extend([PAD+size(i),PAGE-PAD-1])
        for idx in spots:
            page[:]=secure
            page[idx]=int(page[idx])^1
            need(check(page)==0,'changed byte');errors+=1
        for pos in [PAD,2*PAD,3*PAD,3*PAD+1,3*PAD+2,3*PAD+3,PAD+size(i)-1]:
            page[:]=secure
            page[pos]=v.TOKEN
            need(check(page)==0,'unwritten');errors+=1
        page[:]=secure
        need(check(page,i+6)==0,'same slot, prior marker');errors+=1
        page[:]=secure
        need(check(page,i+24)==0,'wrong group');errors+=1
        v.initialize(page)
        errors+=reject(reader.consume,page,ref,i,255-marker(i))
    print('CPU pages',valid,'negative cases',errors)
if __name__=='__main__':
    if len(sys.argv)==1:geometry()
    elif len(sys.argv) in (2,3):
        import consume128 as v
        consumer(Path(sys.argv[1]),sys.argv[2] if len(sys.argv)>2 else v.FROZEN)
    else:raise ValueError('arguments')
