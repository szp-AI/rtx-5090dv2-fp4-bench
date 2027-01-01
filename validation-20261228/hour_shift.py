"""Relative hour buckets for the sealed R121 transcript. No event or account access.
Reconstruct clock-adjusted endpoints without resetting to a clock label each day.
Sensitivity bounds allow a *common* origin translation, then relative receipt error.
"""
from pathlib import Path
from bisect import bisect_right as upper
from collections import Counter
import sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE if (HERE/'receipt_resolution.py').is_file() else HERE.parent/'public'
sys.path.insert(0,str(ROOT))
from receipt_resolution import source,read,UNIT as U,segments,locate,need,N,encode
H=3600*U
def limits(left,right,start,finish,pad,origin):
    """Extrema over integer x in [0,origin] with window (start+x,finish+x].
    Each record has a possible mark in [left-pad,right+pad].
    """
    need(0<=origin and pad>=0 and 0<=start<finish,'bounds')
    def sweep(lo,hi,mode):
        # For the lower envelope a whole record must be inside. The upper
        # envelope just requires a nonempty intersection.
        changes=Counter()
        for x,y in zip(lo,hi,strict=True):
            a=max(0,x-finish);b=min(origin+1,y-start)
            if a<b:changes[a]+=1;changes[b]-=1
        prev=0;total=0;levels=[]
        for k,jump in sorted(changes.items()):
            if k>prev:levels.append(total)
            total+=jump;prev=k
        if prev<=origin:levels.append(total)
        need(total==0 and levels,'coverage')
        return mode(levels)
    return [sweep((x+pad for x in right),(x-pad for x in left),min),
            sweep((x-pad for x in left),(x+pad for x in right),max)]
def summary(times,track):
    need(times==sorted(times) and times[0]>3*U and times[-1]<N*U,'support')
    bands=[locate(x,track)for x in times]
    lo=[p for p,q,t in bands];hi=[q for p,q,t in bands]
    need(lo==sorted(lo) and hi==sorted(hi) and all(0<=r-l<H-2*U for l,r in zip(lo,hi)),'time bands')
    def parts(z):
        marks=[upper(z,i*H)for i in range(73)]
        return [q-p for p,q in zip(marks,marks[1:])]
    wall=parts(times);nom=parts(lo)
    daily=[];moved=0
    labels=lambda t:(t-1)//H
    for k in range(3):
        l=24*k;r=l+24
        x=wall[l:r];y=nom[l:r]
        hist=Counter(a-b for a,b in zip(y,x))
        count=sum(labels(t)!=labels(v) for t,v in zip(times,lo) if l<=labels(t)<r)
        moved+=count
        daily.append(dict(original=sum(x),corrected=sum(y),moved=count,
                 logged_range=[min(x),max(x)],elapsed_range=[min(y),max(y)],
                 changes=[[k,hist[k]]for k in sorted(hist)]))
    edge=N*U;remaining=[v-edge for v in lo if v>edge]
    need(len(remaining)==1 and U<remaining[0]<2*U,'final receipt boundary')
    diff=remaining[0]-U
    possible=[]
    for pad,origin in [(0,0),(U,0),(0,U),(diff-1,U),(diff,U),(U,U)]:
        spans=[limits(lo,hi,t,t+24*H,pad,origin)for t in range(0,edge,24*H)]
        total=limits(lo,hi,0,edge,pad,origin)
        # Only near-boundary records can change. Omit those which are
        # entirely exterior for every admissible translation.
        buckets=[]
        for i in range(72):
            a=i*H;b=a+H
            left=upper(hi,a-pad);right=upper(lo,b+origin+pad)
            buckets.append(limits(lo[left:right],hi[left:right],a,b,pad,origin))
        possible.append(dict(extra_ticks=pad,origin_ticks=origin,days=spans,all=total,
            ambiguous_hours=sum(i!=j for i,j in buckets),range_hour=[min(x for x,y in buckets),max(y for x,y in buckets)],
            changeable_ends=sum(upper(lo,t+origin+pad)!=upper(hi,t-pad) for t in range(H,edge+1,H))))
    return dict(schema='clock-hour-boundaries-1',events=len(track)-1,tick_hz=U,elapsed_ticks=edge-track[-1][2],
        received=len(times),adjusted=sum(nom),moved=moved,reclassified=sum(x!=y for x,y in zip(wall,nom)),
        extra_to_reenter=diff,min_symmetric_ticks=(diff+1)//2,days=daily,bounds=possible,pool=None)
def compute(w):
    log,a=source(w)
    times=[(t-a)*U for v in log.supported for t,*_ in v['outcomes'] if a<t<=a+N]
    clock=read(w/'steady/clock_fields-0.json')
    need(clock['duration']==N and clock['unit']==U and N==72*3600,'clock')
    t=segments([(x['old'],x['new']) for x in clock['events']],N)
    r=summary(times,t)
    need([x['original']for x in r['days']]==[2654,2697,2747] and
         [x['corrected']for x in r['days']]==[2654,2697,2746] and
         r['bounds'][0]['all']==r['bounds'][1]['all']==[8097,8097],'R121 and R133')
    return r
def examples():
    from itertools import product,combinations_with_replacement
    cases=0
    for spans in combinations_with_replacement([(i,j)for i in range(6)for j in range(i,min(6,i+3))],2):
        l,h=zip(*spans)
        for origin in range(3):
            for pad in (0,1):
                for a,b in [(0,1),(0,3),(1,3),(1,4),(2,4)]:
                    counts=[sum(a+x<z<=b+x for z in points) for x in range(origin+1)
                            for points in product(*(range(i-pad,j+pad+1)for i,j in spans))]
                    need(limits(l,h,a,b,pad,origin)==[min(counts),max(counts)],'edge enumeration')
                    cases+=1
    return cases
if __name__=='__main__':
    tests=examples()
    if sys.argv[1:]==['--test']:print(tests)
    else:
        need(len(sys.argv)in(2,3)and sys.argv[2:]in([],['--write']),'archive')
        out=compute(Path(sys.argv[1]))
        raw=encode(out)+b'\n';target=HERE/'hour_shift.json'
        if sys.argv[2:]:
            with target.open('xb')as f:f.write(raw)
        need(target.read_bytes()==raw,'hour ledger')
        print(tests,'edges, reclassified',out['reclassified'],'receipts moved',out['moved'])
