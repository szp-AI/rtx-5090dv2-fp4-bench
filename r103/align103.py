"""Compare equal work using the PM grid alone. Use markers only with a common allocation."""
from pathlib import Path
from itertools import accumulate
from bisect import bisect_left
import math,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan103 as p,record75 as marker
from plan103 import need,match102,PER,TOTAL,CREDIT,WARPS
CAPS=(1536,1152,896,768,640,512,384,256,192,128,96,64)
def nat(v):return type(v) is int and 0<=v<2**53
def counter(v):
    need(type(v) is list and len(v)==4 and all(type(x) in (float,int) and math.isfinite(x) and
         0<=x<2**53 and x==int(x) for x in v),'integer count')
    return list(map(int,v))
def grid(q,tag):
    need(set(q)==set('tag ordinal event_ns reversed initial reason overflow period grid cap bytes filled'.split()),'PM fields')
    need(q['tag']==tag and tag in p.TAGS and type(q['reversed']) is bool,'tag')
    need(all(nat(q[k]) for k in 'ordinal event_ns reason overflow period cap bytes filled'.split()),'decode fields')
    n=q['cap'];step=q['period'];rows=q['grid']
    want=(1200000*p.DURATION+1500000+n-5)//(n-4) if n in CAPS else 0
    need(n in CAPS and step==max(p.PERIOD,8000*((want+7999)//8000))<=p.MAXIMUM,'time plan')
    need(q['reason']==2 and q['overflow']==0 and 0<q['bytes']<=96*1024**2 and
         type(rows) is list and 64<=q['filled']==len(rows)+1<n,'incomplete')
    first=counter(q['initial'])
    need(first[2]==0,'initial bin contains Tensor work')
    data=[]
    for x in rows:
        need(type(x) is list and len(x)==5 and nat(x[0]) and abs(x[0]-step)<=128,'sampling interval')
        data.append([x[0],*counter(x[1:])])
    prefix=[list(accumulate(row,initial=0)) for row in zip(*data,strict=True)]
    totals=[seq[-1]+a for seq,a in zip(prefix[1:],first,strict=True)]
    need(all(0<x<2**53 for x in totals) and totals[2]==TOTAL,'exact Tensor count')
    return data,prefix,totals

def interval(prefix,lo,hi):
    def rank(v):return TOTAL*v//100 if v<=50 else TOTAL-TOTAL*(100-v)//100
    n=rank(lo);m=rank(hi)
    t,e,a,c,j=prefix
    x=bisect_left(c,n)-1;y=bisect_left(c,m)-1
    need(0<=x<x+1<y<len(t)-1 and c[x]<n<=c[x+1] and c[y]<m<=c[y+1],'quantile resolution')
    # Include every intervening bin, even one without Tensor work.
    inner=[r[y]-r[x+1] for r in prefix]
    outer=[r[y+1]-r[x] for r in prefix]
    need(inner[0]>0 and inner[2]>0 and inner[3]<=m-n<=outer[3],'positive interior')
    return dict(percent=[lo,hi],crossing_bins=[x,y],instructions=m-n,core=inner,cover=outer)

def aligned(row,ts,counts,details=None):
    if row['mode']<2:
        need(row['markers'] is None,'disabled')
        return None
    g=row['markers']
    # With the fixed paired binary the first and fourth recorded samples
    # bracket the entire per-warp work. Avoid any SM or process identifier.
    _,items=marker.decode(g,2)
    parts=[(r[0],r[3]) for r in items]
    need(len(parts)==WARPS and min(s for s,e in parts)==0 and max(e for s,e in parts)==g['span_ns']
       and all(x[0]<=x[1]<x[2]<=x[3] for x in items),'warp span')
    first_exit=min(r[2] for r in items)
    info=match102.fit(parts,ts,counts,PER,details)
    info.update(exit_ns=first_exit,span_ns=g['span_ns'],until=None)
    if info['allocation'] is None:return info
    lo,hi=info['open_ns']
    # Origins are never assumed equal. The last entry in each list
    # measures progress up to the earliest retained first exit timestamp.
    info['until']=[match102.anchored(parts,ts,counts,PER,lo,hi,p.WINDOWS+[first_exit],CREDIT,3352000,z)
                   for z in p.PADS]
    return info

def one(q,row,details=None):
    need(row['phase']=='pm' and q['event_ns']==row['event_ns'],'association')
    items,sums,totals=grid(q,row['tag'])
    counts=[v[3] for v in items]
    mark=aligned(row,sums[0],counts,details)
    hit=[i for i,t in enumerate(counts) if t]
    return dict(index=row['index'],tag=q['tag'],pass_index=row['side'],event_ns=row['event_ns'],
        exact=sum(counts)==TOTAL,first_inverted=q['reversed'],period=q['period'],bins=len(items),
        elapsed=sums[0][-1],total=totals,initial=counter(q['initial']),
        a_above_e=sum(a>e for dt,e,a,t,j in items),j_below_t=sum(j<t for dt,e,a,t,j in items),
        internal_empty=hit[-1]-hit[0]+1-len(hit),alignment=mark,
        intervals=[interval(sums,a,b) for a,b in p.SLABS])
def compare_ends(info):
    x=info['intervals'][0];y=info['intervals'][-1]
    need(x['instructions']==y['instructions'],'equal work')
    def side(k):
        a,b=x['core'][k],x['cover'][k]
        c,d=y['core'][k],y['cover'][k]
        return 'early_less' if b<c else 'late_less' if d<a else 'overlap'
    return dict(time=side(0),elapsed_cycles=side(1),active_cycles=side(2),issued=side(4))
def report(info,rows):
    need(len(info)==96 and len(rows)==296,'complete')
    out={}
    for k in p.TAGS:
        matched=[(q,rows[8+3*i:11+3*i]) for i,q in enumerate(info) if q['tag']==k]
        need(len(matched)==24,'assignment')
        sample=[q for q,_ in matched]
        active=[q for q in sample if q['alignment'] is not None]
        exact=[q for q in active if q['alignment']['until'] is not None]
        before=[r[0]['event_ns'] for q,r in matched];center=[r[1]['event_ns'] for q,r in matched]
        after=[r[2]['event_ns'] for q,r in matched]
        pairs=[compare_ends(q) for q in sample]
        outcomes={field:[sum(v[field]==case for v in pairs) for case in ('early_less','overlap','late_less')] for field in pairs[0]}
        out[k]=dict(n=len(sample),exposure_ns=[sum(v) for v in [before,center,after]],
            pm_slower_than_both=sum(b>max(a,c) for a,b,c in zip(before,center,after)),
            above_127ms=[sum(t>p.THRESHOLD for t in w) for w in [before,center,after]],
            ordered_comparisons=outcomes,marked=len(active),offset_certificates=len(exact),
            no_common_assignment=len(active)-len(exact),body_empty=sum(q['internal_empty'] for q in sample))
    return out