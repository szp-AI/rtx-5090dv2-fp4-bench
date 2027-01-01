"""Fixed-width held-out transfers. CPU byte reference and negative controls."""
import json,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import rot_copy as tx
from rot_copy import PAD,STRIDE,WORDS,need,sha
def invalid(dest,gold):
    before=sha(dest.tobytes())
    try:tx.init(np,dest,gold)
    except ValueError:
        need(before==sha(dest.tobytes()),'failed before writes')
        return 1
    raise ValueError('bad input accepted')
def test():
    # Independent, bytewise expectation. Exercise all byte lanes of the wide array.
    n=4*WORDS
    need(n%256==0 and STRIDE==n+PAD*2,'fixed geometry')
    values=bytes((37*i+13)%256 for i in range(256))*(n//256)
    guard=bytes([105])*PAD
    target=guard+values.translate(bytes(range(255,-1,-1)))+guard
    fingerprint=sha(target)
    source=np.zeros(n+16,dtype='u1')
    dest=np.zeros(STRIDE+16,dtype='u1')
    count=0
    for i in range(8):
        source.fill(43)
        source[1+i:1+i+n]=np.frombuffer(values,dtype='u1')
        gold=source[1+i:1+i+n].view('<u4')
        gold.flags.writeable=False
        old=sha(source)
        for j in range(8):
            dest.fill(71)
            begin=1+j
            host=dest[begin:begin+STRIDE]
            tx.init(np,host,gold)
            need(sha(host)==fingerprint and np.array_equal(host,np.frombuffer(target,dtype='u1')),'all bytes')
            need((dest[:begin]==71).all() and (dest[begin+STRIDE:]==71).all(),'overrun')
            count+=1
        need(sha(source)==old,'source untouched')
    failures=0
    overlap=host[PAD:-PAD].view('<u4')
    overlap.flags.writeable=False
    readonly=host.view()
    readonly.flags.writeable=False
    for h,g in [(host,overlap),(host,gold.copy()),(host,gold.view('f4')),(host,gold[:-1]),
                (host,gold[::-1]),(host,gold.reshape(-1,2)),(readonly,gold),(host[:-1],gold),
                (host.view('i1'),gold),(host[::-1],gold),(host.reshape(-1,2),gold)]:
        failures+=invalid(h,g)
    need(count==64 and failures==11,'test counts')
    print(json.dumps(dict(cases=count,bytes=count*STRIDE,expected=fingerprint,
                          rejected=failures,device_runs=0),separators=(',',':')))
if __name__=='__main__':test()
