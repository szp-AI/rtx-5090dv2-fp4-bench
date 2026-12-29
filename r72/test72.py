"""Marker integrity and schedule coverage. Tests never create a device context."""
from pathlib import Path
from itertools import permutations
from collections import Counter
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shape72 as s,marks72 as m,review72 as r,launch72
from shape72 import need,K,labels
def summary(n,w):
    z=m.stats([30400000]*n)
    return dict(blocks=n,moved=0,distinct=170,span=30400000,elapsed_ns=z,starts_ns=m.stats([0]*n),
        ends_ns=z,usable=True,cycles=m.stats([82080000]*n),effective_kHz=m.stats([2700000]*n),
        within_range_kHz=m.stats([0]*170),distribution=[[12//w,170]],latest=[12//w]*170)
def rejects(call):
    try:call()
    except (ValueError,TypeError,KeyError,IndexError,AssertionError):return 1
    raise RuntimeError('missed fault')
def rows(plan):
    out=[]
    for j,(phase,rep,g,i,k,tag) in enumerate(launch72.jobs(plan)):
        fn,w,b,on=s.parse(tag)
        u=14*10**9+j*42*10**6
        d=31420000 if tag not in ('q0','p2') else 32000000 if tag=='q0' else 30200000
        out.append(dict(phase=phase,rep=rep,group=g,index=i,slot=k,tag=tag,words=s.WORDS,errors=0,guard=True,
            include_start=u,begin_ns=u+10**5,end_ns=u+10**5+d,checked_ns=u+d+4000000,
            event_ns=d-20000,wall_ns=d,markers=summary(b,w) if on else None))
    return out
def cases():
    p=s.schema();d=rows(p)
    need(len(d)==630 and r.validate(d,p)==0,'coverage')
    q=r.score(d[42:]);need(q['nominees']==['p2'],'decision')
    failures=0
    for j,x in enumerate(d):
        fn,w,b,on=s.parse(x['tag'])
        if on:
            v=x['markers']
            for key in ('cycles','ends_ns','effective_kHz','starts_ns','elapsed_ns','within_range_kHz'):
                for field in range(5):
                    t=deepcopy(v);t[key][field]=-1
                    failures+=rejects(lambda:m.audit(t,b,on))
            for key,a in [('span',0),('latest',[]),('distinct',169),('distribution',[[1,1]]),('moved',1)]:
                t=dict(v);t[key]=a
                failures+=rejects(lambda:m.audit(t,b,on))
        else:failures+=rejects(lambda:m.audit({},b,on))
    for name,bad in [('guard',False),('slot',14),('words',0),('errors',1),('begin_ns',0),('event_ns',0),('tag','x')]:
        k=d[17][name];d[17][name]=bad
        failures+=rejects(lambda:r.validate(d,p))
        d[17][name]=k
    need(failures==45*(6*35+8)+7,'fault count')
    print('Synthetic positions',len(d),failures)
def buffers():
    import numpy as np
    count=0
    for w in K:
        b=2040//w
        buf=np.full(m.BYTES,0x96,dtype='u1')
        need(m.record(np,buf,b,False) is None,'disabled')
        q=buf[m.PAD:m.PAD+b*64].view('<u4').reshape(-1,8)
        slots=np.arange(b*2,dtype='<u4')
        loc=2*((slots//2)%170)+5
        q[:,4]=q[:,5]=loc;q[:,6]=400;q[:,7]=slots^0x6d3c2da7
        x=q[:,:4].view('<u8')
        for edge in (0,1):
            x[edge::2,0]=2**32-500+30400000*edge
            x[edge::2,1]=2**35-991+82080000*edge
        need(m.record(np,buf,b,True)==summary(b,w),'record')
        count+=rejects(lambda:m.record(np,buf,b,False))
        for idx in (m.PAD-1,m.PAD+b*64,m.PAD+28):
            buf[idx]^=1;count+=rejects(lambda:m.record(np,buf,b,True));buf[idx]^=1
        q[1,5]+=1
        bad=m.record(np,buf,b,True)
        need(not bad['usable'] and bad['moved']==1,'migration')
        m.audit(bad,b,True)
    need(count==24,'guard mutations')
    print('Synthetic marker buffers checked',count)
if __name__=='__main__':
    if sys.argv[1:]==['--triple']:
        import repeat72
        block=rows(s.schema())
        series=[]
        for i in range(3):
            for seq,r0 in enumerate(block):
                q=deepcopy(r0)
                for k in ['include_start','begin_ns','end_ns','checked_ns']:q[k]+=i*24*10**9-seq*5*10**6
                series.append(q)
        for i in range(3):need(r.validate(series[630*i:630*(i+1)],s.schema())==0,'synthetic repeat')
        print(s.enc(dict(synthetic=True,rows=series,score=repeat72.combine(series))).decode())
        sys.exit()
    if sys.argv[1:]==['--pipe']:
        pts=rows(s.schema())
        print(s.enc(dict(synthetic=True,rows=pts,score=r.score(pts[42:]))).decode())
        sys.exit()
    cases()
    if sys.argv[1:]==['--buffers']:buffers()
