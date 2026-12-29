"""Retain relative times, block-local cycle differences and anonymous per-batch group membership."""
from pathlib import Path
import sys,base64,zlib,struct
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scheme75 as p,marks69 as first
from scheme75 import need,digest,WARPS
PAD=16384
LENGTH=2*PAD+32*4*WARPS
XOR=0xa1d5bc68
def pack(np,buf,key,w,mode,event,wall):
    need(buf.dtype==np.dtype('u1') and buf.shape==(LENGTH,) and buf.flags.c_contiguous,'trace size')
    slots=WARPS//w
    on=mode>=2
    if key=='dynamic' and on:
        # Preserve the original R69 format for the block-leader control.
        live=2*16*slots
        need((buf[:PAD]==0x96).all() and (buf[PAD+live:]==0x96).all(),'prior boundaries')
        prior=np.full(first.LENGTH,0x96,'u1')
        prior[first.GUARD:first.GUARD+live]=buf[PAD:PAD+live]
        d=first.condense(np,prior,slots,True)
        first.validate(d,slots,True,event,wall)
        return d
    if not on:
        need((buf==0x96).all(),'disabled trace')
        return None
    need(w in p.WIDTHS and key=='paired' and (buf[:PAD]==0x96).all() and (buf[-PAD:]==0x96).all(),'boundary')
    view=buf[PAD:-PAD].view('<u4').reshape(4*WARPS,8)
    need(np.array_equal(view[:,7],np.arange(4*WARPS,dtype='<u4')^XOR),'warp indices')
    count=view[0,6]
    need(0<count and (view[:,6]==count).all() and (view[:,4:6]<count).all(),'SM read')
    sm=view[:,4:6].reshape(slots,8*w)
    stable=(sm==sm[:,:1]).all(axis=1)
    data=view[:,:4].view('<u8').reshape(slots,w,4,2)
    clock=data[:,:,:,1];t=data[:,:,:,0]
    need((t[:,:,1:]>=t[:,:,:-1]).all() and t.min()>0,'timer order')
    span=int(t.max()-t.min())
    need(0<span<=min(event,wall)+200000 and (t[:,:,2]>t[:,:,1]).all(),'timer coverage')
    rel=t-t.min()
    dc=clock-clock.min(axis=(1,2),keepdims=True)
    usable=stable&(clock[:,:,1:]>=clock[:,:,:-1]).all(axis=(1,2))&(dc.max(axis=(1,2))<2**32)
    usable&=(clock[:,:,2]>clock[:,:,1]).all(axis=1)
    dc[~usable]=0
    # Rank by the first observed block in this launch. Never persist the original location.
    roles=np.full(slots,255,dtype='u1')
    if usable.any():
        seen,idx,inv=np.unique(sm[usable,0],return_index=True,return_inverse=True)
        need(len(seen)<=170,'unit count')
        roles[usable]=np.argsort(np.argsort(idx))[inv]
    # Eight little-endian integers per warp. Transpose the byte columns to improve compression.
    arr=np.concatenate([rel,dc],axis=2).astype('<u4',copy=False).reshape(WARPS,8)
    encoded=roles.tobytes()+arr.view('u1').reshape(WARPS,32).T.tobytes()
    return dict(size=len(encoded),sha=digest(encoded),unresolved=int((~usable).sum()),
        split=int((~stable).sum()),span_ns=span,data=base64.b64encode(zlib.compress(encoded,2)).decode('ascii'))

def decode(d,w):
    size=WARPS//w+32*WARPS
    need(set(d)==set('size sha unresolved split span_ns data'.split()) and
        all(type(d[k]) is int for k in ('size','unresolved','split','span_ns')) and
        d['size']==size and 0<=d['split']<=d['unresolved']<=WARPS//w,'packed record')
    text=d['data']
    need(type(text) is str and 0<len(text)<2*size,'payload bounds')
    block=base64.b64decode(text,validate=True)
    need(base64.b64encode(block).decode('ascii')==text,'base64')
    decoder=zlib.decompressobj()
    body=decoder.decompress(block,size+1)
    need(decoder.eof and not decoder.unused_data and len(body)==size and digest(body)==d['sha'],'payload')
    roles=body[:WARPS//w]
    last=-1
    for key in roles:
        if key!=255:
            need(key<170 and key<=last+1,'anonymous group')
            last=max(last,key)
    need(roles.count(255)==d['unresolved'],'unknown')
    raw=bytearray(WARPS*32)
    for j in range(32):
        a=len(roles)+j*WARPS
        raw[j::32]=body[a:a+WARPS]
    return roles,list(struct.iter_unpack('<8I',raw))
def describe(q):
    v=sorted(q)
    if not v:return []
    n=len(v)
    return [n,v[0],v[(n-1)//2]+v[n//2],v[(99*n-1)//100],v[-1],sum(v)]
def summarize(d,w,event,wall,sync):
    roles,rows=decode(d,w)
    span=d['span_ns']
    need(0<span<=min(event,wall)+200000 and len(rows)==WARPS and
        min(r[0] for r in rows)==0 and max(r[3] for r in rows)==span,'span')
    valid=[];ends={};counts=Counter(roles)
    for b,key in enumerate(roles):
        group=rows[b*w:(b+1)*w]
        need(all(x[0]<=x[1]<x[2]<=x[3] for x in group),'timer order')
        if key==255:
            need(all(sum(x[4:])==0 for x in group),'unknown cycles')
            continue
        need(all(x[4]<=x[5]<x[6]<=x[7] for x in group) and min(x[4] for x in group)==0,'cycles')
        valid.append(group)
        ends[key]=max(ends.get(key,0),max(x[3] for x in group))
    loc=None
    if len(ends)==170 and not d['unresolved']:
        mean=48//w;mx=max(counts.values())
        excess=[ends[k] for k,n in counts.items() if n>mean]
        last=max(v for k,v in ends.items() if counts[k]<=mean)
        loc=dict(extra=mx-mean,above=len(excess),tail_ns=span-last,
            last_excess=span>last,last_maximum=all(counts[k]==mx for k,e in ends.items() if e==span))
    def bracket(shift,g):
        waits=[];arrives=[];releases=[];margins=[]
        for block in g:
            a=[x[shift] for x in block];b=[x[shift+1] for x in block]
            waits.extend(v-u for u,v in zip(a,b))
            arrives.append(max(a)-min(a));releases.append(max(b)-min(b))
            margins.append(min(b)-max(a))
        return dict(sampled=describe(waits),arrival=describe(arrives),release=describe(releases),
            margin=describe(margins),negative=sum(v<0 for v in margins))
    result=dict(span_ns=span,eligible_blocks=len(valid),placement=loc,sync=sync,
        ns=[bracket(i,[rows[j:j+w] for j in range(0,WARPS,w)]) for i in (0,2)],
        cycles=[bracket(i,valid) for i in (4,6)])
    for t,k in [('ns',1),('cycles',5)]:
        result['body_'+t]=describe([x[k+1]-x[k] for g in valid for x in g])
    return result
