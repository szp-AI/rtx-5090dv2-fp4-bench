"""Walk all proof bindings using CPU arrays. No device, timing or capture."""
from pathlib import Path
from types import SimpleNamespace
from ctypes import c_uint
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan101 as p,proof101
from plan101 import digest,need

def walk():
    q=p.proof()
    inputs=proof101.inputs_for(q)
    host=inputs[0]
    w=SimpleNamespace(arms=q['arms'],gold=[None]*len(host),
        ins=[[[ab[0],ab[1],None,c_uint(n)]] for ab,_,n in host])
    count=mismatch=0
    previous={}
    distinct={}
    for r in q['order']:
        key=proof101.bind(q,w,inputs,r,c_uint)
        _,i,_,k=key
        need(list(key)==r[:4],'order')
        buf=w.ins[i][0]
        need(buf[3].value==r[6],'wrong parameter')
        need(buf[0] is host[i][0][0] and buf[1] is host[i][0][1],'panels')
        y=w.gold[i]
        need(y.flags.c_contiguous and y.size==p.WORDS and y.dtype=='<u4','width')
        h=digest(memoryview(y))
        need(h==r[7],'bound reference')
        if (i,k) in previous:
            need(previous[i,k]!=h,'stale reference would escape')
            mismatch+=1
        previous[i,k]=h
        distinct.setdefault(i,set()).add(h)
        count+=1
    need(count==717 and mismatch==359 and len(previous)==358,'counts')
    need([len(distinct[t]) for t in range(45)]==16*[2]+[5]+28*[2],'references')
    print('Bound reference words',p.WORDS*count,'detected stale references',mismatch)
if __name__=='__main__':walk()