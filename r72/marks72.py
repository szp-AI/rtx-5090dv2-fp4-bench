"""Retain only aggregate differences. Never retain the original timer, position, or cycle values."""
from pathlib import Path
from collections import Counter,defaultdict
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from shape72 import need,TOTAL
PAD=16384
BYTES=2*32*TOTAL+2*PAD
NS=10**9
def stats(q):
    v=sorted(q)
    need(len(v)>0,'empty')
    return [len(v),v[0],v[(len(v)-1)//2]+v[len(v)//2],v[-1],sum(v)]
def record(np,a,blocks,on):
    need(a.dtype==np.dtype('uint8') and a.shape==(BYTES,) and 170<=blocks<=TOTAL,'size')
    tail=PAD+64*blocks*int(on)
    need((a[:PAD]==0x96).all() and (a[tail:]==0x96).all(),'marker guard')
    if not on:return None
    q=a[PAD:tail].view('<u4').reshape(2*blocks,8)
    need(np.array_equal(q[:,7],np.arange(2*blocks,dtype='<u4')^0x6d3c2da7),'indices')
    need(q[0,6]>0 and (q[:,6]==q[0,6]).all() and (q[:,4:6]<q[:,6:7]).all(),'SM range')
    # Four observations of location per block. No assumption of dense numbering.
    moves=int(((q[:,4]!=q[:,5]).reshape(-1,2).any(axis=1)|(q[::2,4]!=q[1::2,4])).sum())
    values=q[:,:4].view('<u8')
    t0=values[::2,0];t1=values[1::2,0];c0=values[::2,1];c1=values[1::2,1]
    dt=t1-t0;dc=c1-c0
    delta=t0-t0.min()
    need((dt<2*NS).all() and (dt>0).all() and (delta<2*NS).all(),'time order')
    finish=delta+dt
    span=int(finish.max())
    ids=q[::2,4].tolist()
    summary=dict(blocks=blocks,moved=moves,distinct=len(set(ids)),span=span,
        elapsed_ns=stats(dt.tolist()),starts_ns=stats(delta.tolist()),ends_ns=stats(finish.tolist()))
    if moves or not ((dc>0).all() and (dc<2**35).all()):
        summary.update(usable=False)
        return summary
    work=Counter(ids)
    count=Counter(work.values())
    last=set(ids[i] for i in np.flatnonzero(finish==span))
    speed=[int(a)*10**6//int(b) for a,b in zip(dc,dt,strict=True)]
    one=defaultdict(list)
    for lane,t in zip(ids,speed,strict=True):one[lane].append(t)
    dev=[max(y)-min(y) for y in one.values()]
    summary.update(usable=True,cycles=stats(dc.tolist()),effective_kHz=stats(speed),within_range_kHz=stats(dev),
        distribution=[list(z) for z in sorted(count.items())],latest=sorted(work[i] for i in last))
    return summary
def distribution(q,n):
    need(type(q) is list and len(q)==5 and all(type(x) is int and 0<=x<2**53 for x in q),'five numbers')
    k,a,m,b,t=q
    need(k==n and n*a<=t<=n*b and 2*a<=m<=2*b and
         a*(n-1)+b<=t<=a+b*(n-1) and (n%2==0 or m%2==0),'summary')
    if n==1:need(a==b==t and m==2*t,'one')
    elif n==2:need(a+b==m==t,'two')
    else:
        j=n//2;lo=m//2;hi=m-lo
        lower,upper=(j*a+j*hi+b,a+j*lo+j*b) if n%2 else ((j-1)*a+lo+(j-1)*hi+b,a+(j-1)*lo+hi+(j-1)*b)
        need(lower<=t<=upper,'central pair bounds')
def audit(s,n,active):
    if not active:
        need(s is None,'absent')
        return
    common='blocks moved distinct span elapsed_ns starts_ns ends_ns usable'.split()
    extra='cycles effective_kHz within_range_kHz distribution latest'.split()
    need(type(s['usable']) is bool and set(s)==set(common+(extra if s['usable'] else [])),'marker columns')
    need(type(s['blocks']) is int and s['blocks']==n and type(s['moved']) is int and 0<=s['moved']<=n and
        type(s['distinct']) is int and 1<=s['distinct']<=n and type(s['span']) is int,'counts')
    for k in common[4:7]:distribution(s[k],n)
    need(0<s['elapsed_ns'][1]<=s['elapsed_ns'][3]<=s['span']==s['ends_ns'][3] and
        s['starts_ns'][1]==0 and s['starts_ns'][3]<s['span'] and
        s['starts_ns'][4]+s['elapsed_ns'][4]==s['ends_ns'][4],'clock spans')
    if not s['usable']:return
    need(s['moved']==0,'migration')
    a=s['distribution']
    need(all(type(x) is int and 1<=x<=n for v in a for x in v)
        and [k for k,c in a]==sorted(set(k for k,c in a)) and sum(k*c for k,c in a)==n and
        sum(c for k,c in a)==s['distinct'],'positions')
    last=s['latest']
    need(last and all(type(x) is int for x in last) and sorted(last)==last and
        Counter(last)<=Counter(dict(a)),'latest')
    distribution(s['cycles'],n)
    distribution(s['effective_kHz'],n)
    distribution(s['within_range_kHz'],s['distinct'])
    # Rates are floor(cycles * 1e6 / elapsed_ns), in kHz.
    lo,hi=s['effective_kHz'][1:4:2]
    need(s['cycles'][1]>0 and s['cycles'][3]<2**35 and
        lo*s['elapsed_ns'][4]<=s['cycles'][4]*10**6<(hi+1)*s['elapsed_ns'][4],'weighted rate')
