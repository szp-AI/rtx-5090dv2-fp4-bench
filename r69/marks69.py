"""Markers stay in memory. Only within-launch, exchangeable summaries survive."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from shapes69 import need,SIZE
GUARD=128
SLOTS=2*8160
LENGTH=2*GUARD+SLOTS*16
COOKIE=0x7b631927

def condense(np,buf,blocks,enabled):
    need(buf.dtype==np.dtype('u1') and buf.shape==(LENGTH,) and buf.flags.c_contiguous,'trace shape')
    live=2*blocks if enabled else 0
    need(0<=live<=SLOTS and (buf[:GUARD]==0x96).all() and
         (buf[GUARD+16*live:]==0x96).all(),'marker padding')
    if not enabled:return None
    x=buf[GUARD:GUARD+live*16].view('<u4').reshape(live,4)
    need(np.array_equal(x[:,3],np.arange(live,dtype='<u4')^COOKIE),'tag')
    stamp=x[:,0].astype('<u8')+(x[:,1].astype('<u8')<<32)
    origin=stamp.min()
    need(origin>0 and 0<int(stamp.max()-origin)<1500000000,'timer range')
    lo,hi=(stamp-origin).astype('i8').reshape(-1,2).T
    sm0,sm1=x[:,2].reshape(-1,2).T
    need((hi>lo).all() and (x[:,2]!=0xffffffff).all(),'identifier or order')
    first,n0=np.unique(sm0,return_counts=True)
    last,n1=np.unique(sm1,return_counts=True)
    need(len(np.union1d(first,last))<=170,'active units')
    def counts(v):
        return [[int(a),int(b)] for a,b in zip(*np.unique(v,return_counts=True),strict=True)]
    delta=int((sm0!=sm1).sum())
    d=dict(span_ns=int(hi.max()),changed=delta,entry=counts(n0),exit=counts(n1),groups=[])
    if delta:return d
    perm=np.argsort(sm0,kind='stable')
    starts=np.r_[0,n0.cumsum()[:-1]]
    opening=np.minimum.reduceat(lo[perm],starts)
    release=np.maximum.reduceat(hi[perm],starts)
    final_start=np.maximum.reduceat(lo[perm],starts)
    busy=np.add.reduceat((hi-lo)[perm],starts)
    def range3(v):return [int(v.min()),int(2*np.median(v)),int(v.max())]
    for k,m in d['entry']:
        sel=n0==k
        d['groups'].append([k,m,range3(opening[sel]),range3(final_start[sel]),range3(release[sel]),
                            range3(busy[sel]),int(busy[sel].sum())])
    return d

def hist(v,blocks):
    need(type(v) is list and 0<len(v)<=170 and
        all(type(c) is list and len(c)==2 and all(type(a) is int and a>0 for a in c) for c in v),'bins')
    need(sum(k*m for k,m in v)==blocks and sum(m for k,m in v)<=170 and
         sorted(set(k for k,m in v))==[k for k,m in v],'mapped blocks')
def validate(d,blocks,enabled,event,wall):
    if not enabled:
        need(d is None,'unexpected trace')
        return
    need(type(d) is dict and set(d)=={'span_ns','changed','entry','exit','groups'},'trace fields')
    span,delta=d['span_ns'],d['changed']
    need(type(span) is type(delta) is int and 0<span<=min(event,wall)+200000 and
         0<=delta<=blocks and type(d['groups']) is list,'marker span')
    hist(d['entry'],blocks)
    hist(d['exit'],blocks)
    if delta:
        need(d['groups']==[],'location changed')
        return
    need(d['entry']==d['exit'] and [q[:2] for q in d['groups']]==d['entry'],'balanced')
    for k,m,lo,start,end,busy,total in d['groups']:
        for r in [lo,start,end,busy]:
            need(type(r) is list and len(r)==3 and all(type(i) is int for i in r) and
                 0<=2*r[0]<=r[1]<=2*r[2] and (m>2 or r[0]+r[2]==r[1]) and
                 (m>1 or r[0]==r[2]),'extrema')
        need(all(x<=y<z for x,y,z in zip(lo,start,end,strict=True)) and end[-1]<=span and
            type(total) is int and 0<busy[0]<=busy[-1]<=k*span and
            busy[0]*(m-1)+busy[2]<=total<=busy[2]*(m-1)+busy[0],'duration')
        if k==1:need(start==lo,'single CTA')
    need(min(q[2][0] for q in d['groups'])==0 and
         max(q[4][-1] for q in d['groups'])==span,'origin or endpoint')

def outcome(d,w):
    need(w in SIZE,'shape')
    if d['changed'] or sum(m for _,m in d['entry'])!=170:return None
    average=48//w
    maximum=d['entry'][-1][0]
    need(maximum>=average,'load')
    winners=[q[0] for q in d['groups'] if q[4][2]==d['span_ns']]
    tail=[q[4][2] for q in d['groups'] if q[0]<=average]
    excess=[q[4][0] for q in d['groups'] if q[0]>average]
    return dict(extra=maximum-average,above=sum(m for k,m in d['entry'] if k>average),
        last_excess=min(winners)>average,last_maximum=min(winners)==maximum,
        spread_ns=d['span_ns']-max(tail),
        order_margin_ns=(min(excess)-max(tail)) if excess else None,
        busy_ns=sum(q[6] for q in d['groups']))
