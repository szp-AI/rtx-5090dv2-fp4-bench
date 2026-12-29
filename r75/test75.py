"""Generated data, intentionally unrelated to the GPU performance record."""
from pathlib import Path
from copy import deepcopy
import sys,struct,zlib,base64
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scheme75 as p,record75 as m,audit75 as v
from scheme75 import WARPS,need,digest,encoded
def bad(f):
    try:f()
    except (ValueError,IndexError,TypeError,KeyError,zlib.error):return
    raise AssertionError('accepted fault')
def raw(w,sync,move=False,excess=False):
    roles=bytearray(k%170 for k in range(WARPS//w))
    if move:roles[171]=255
    if excess:roles[-1]=0
    rows=[]
    for j in range(WARPS):
        b,i=divmod(j,w)
        t=b*1000+i*4;r=(8*w if sync else 1)
        y=t+1000000
        a=[t,t+r,y,y+r]
        c=[2*(x-b*1000) for x in a] if roles[b]!=255 else [0]*4
        rows.append(a+c)
    return roles,rows
def synth(w,sync,move=False,excess=False):
    roles,rows=raw(w,sync,move,excess)
    blob=b''.join(struct.pack('<8I',*q) for q in rows)
    body=bytes(roles)+b''.join(blob[k::32] for k in range(32))
    return dict(size=len(body),sha=digest(body),unresolved=int(move),split=int(move),
        span_ns=rows[-1][3],data=base64.b64encode(zlib.compress(body,2)).decode('ascii'))
def cpu():
    p0=p.protocol();schedule=p0['schedule'];need(len(schedule)==600,'batches')
    need(sum(p.spec(t)[1] for _,_,_,_,t in schedule)==900,'calls')
    rows=[dict(phase=q,index=i,side=r,pos=j,tag=t,event_ns=1000000,wall_ns=1010000,with_checks_ns=1020000)
          for q,i,r,j,t in schedule[24:]]
    scores,pairs=v.timing(rows,p0)
    need(len(scores)==12 and len(pairs)==14 and
         all(k['ratio']==1 and k['difference']==[48,0,0,0,0,0] for d in pairs.values() for k in d.values()),'contrasts')
    rows[0]['index']=-1
    bad(lambda:v.timing(rows,p0))
    controls=[]
    for w in (2,4):
        for sync,move,excess in [(False,False,False),(True,False,False),(True,True,False),(True,False,True)]:
            d=synth(w,sync,move,excess)
            x=m.summarize(d,w,8000000,8100000,sync)
            valid=WARPS//w-int(move)
            need(x['eligible_blocks']==valid and x['body_cycles'][-1]==2*(1000000-(8*w if sync else 1))*valid*w,'body')
            need(x['ns'][1]['negative']==(0 if sync else WARPS//w),'simultaneity')
            if move:need(x['placement'] is None,'unstable')
            elif excess:need(x['placement']['extra']==1 and x['placement']['last_excess'],'last')
            else:need(x['placement']['extra']==x['placement']['tail_ns']==0,'balance')
            for k,z in [('sha','0'*64),('size',123),('span_ns',10000),('data',d['data'][:-4]),
                       ('unresolved',404),('split',10000)]:
                bad(lambda:m.summarize(dict(d,**{k:z}),w,8000000,8100000,sync))
            controls.append([w,d,x])
    return controls
def buffers():
    import numpy as np
    for w in (2,4):
        for sync,move,excess in [(False,False,False),(True,False,False),(True,True,False),(True,False,True)]:
            modes=2+int(sync);blocks=WARPS//w
            a=np.full(m.LENGTH,0x96,'u1')
            need(m.pack(np,a,'paired',w,0,8000000,8100000) is None,'no samples')
            view=a[m.PAD:-m.PAD].view('<u4').reshape(-1,8)
            roles,q=raw(w,sync,move,excess)
            u=np.asarray(q,dtype='<u8')
            x=view[:,:4].view('<u8')
            x[:,0]=u[:,:4].reshape(-1)+2**38
            x[:,1]=u[:,4:].reshape(-1)+2**39
            ids=(np.arange(blocks,dtype='<u4')%170)*2+9
            if excess:ids[-1]=ids[0]
            view[:,4]=view[:,5]=ids.repeat(4*w);view[:,6]=400
            if move:view[171*4*w,5]=1
            view[:,7]=np.arange(4*WARPS,dtype='<u4')^m.XOR
            def get():return m.pack(np,a,'paired',w,modes,8000000,8100000)
            d=get()
            need(d==synth(w,sync,move,excess),'binary roundtrip')
            for b in [0,m.PAD-1,-m.PAD,-1,m.PAD+28,m.PAD+24]:
                a[b]^=1;bad(get);a[b]^=1
            bad(lambda:m.pack(np,a,'paired',w,1,8000000,8100000))
if __name__=='__main__':
    controls=cpu()
    if sys.argv[1:]==['--pipe']:
        print(encoded(controls).decode())
    else:
        if sys.argv[1:]==['--buffers']:buffers()
        print('Generated layouts and contrasts verified',len(controls))
