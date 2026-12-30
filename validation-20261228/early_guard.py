"""Within-block feasibility and cross-batch rank bounds. Only uses verified R75 timing data."""
from pathlib import Path
from collections import Counter, defaultdict
from bisect import bisect_left,bisect_right
import json,sys,itertools
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/'public')]
import barrier_fit as base
from stream_protocol import need,encode
TAGS=('b2','b4','t2','t4')
TOLERANCE=(0,16,32,64,1024,4096,8192,16000,24000,32000,37104,37105)
RATES=(0,1,2,5,10)
REP=680

def radius(a,b,rate):
    """Minimum integer ns per reading with free warp offsets and +/- rate percent."""
    return max(0,((100-rate)*a-(100+rate)*b+399)//400)
def intervals(block):
    return max(e-s for x,s,e,y,*_ in block),min(y-x for x,s,e,y,*_ in block)
def earliest(bins,c,k):
    first=None
    for group in bins.values():
        points=[]
        for block in group:
            points.append((min(x[k] for x in block),1))
            points.append((max(x[3-k] for x in block),-1))
        count=0
        for t,add in sorted(points):
            count+=add
            if count>c:
                if first is None or first>t:first=t
                break
    return first
def anchored(entry,exit_,worst,rate,p):
    # Conservative allowance for a read and the unknown anchor, in either direction.
    lim=(100-rate)*min(entry,exit_)-200*p
    bound=100+rate
    num=bisect_left(worst,(lim-200*p+bound-1)//bound)
    return [num,lim,bound*worst[0]+200*p,bound*worst[REP-1]+200*p]
def prior(lows,highs,upper,first):
    # Test exits kept only if their entire recorded bracket is earlier than first.
    n=bisect_left(highs,first)
    gaps=[l-h for l,h in zip(lows[:n],upper[:n]) if l>h]
    # Endpoints of the comparison CDF are the only times at which a lead can increase.
    lead,t=max([(0,0)]+[(i+1-bisect_right(lows,h),-h) for i,h in enumerate(upper) if h<first])
    return [n,len(gaps),max([0]+gaps),lead,-t,bisect_right(lows,-t),bisect_right(upper,-t)]
from math import gcd
OFFSET=1240821
def fraction(a,b):
    need(b>0,'positive denominator')
    g=gcd(a,b)
    return [a//g,b//g]
def certificate(block):
    # Divide all times by the minimum permitted clock slope. The least slope is now 1.
    a,b=intervals(block)
    left=[0,1];right=None;fitlo=[0,1];fithi=None
    for x,s,e,y,*_ in block:
        lo=e-s;hi=y-x
        need(lo>0 and hi>=lo,'positive times')
        if x*left[1]>left[0]*hi:left=[x,hi]
        if right is None or s*right[1]<right[0]*lo:right=[s,lo]
        # Choose common transformed separation a, with rate a/d on this warp.
        d=min(a,hi)
        u=max(x,e-d);v=min(s,y-d)
        need(lo<=d<=hi and u<=v and min(a,b)<=d<=a,'possible unshifted entry')
        if u*fitlo[1]>fitlo[0]*d:fitlo=[u,d]
        if fithi is None or v*fithi[1]<fithi[0]*d:fithi=[v,d]
    def diff(l,r):
        return max(0,a*(l[0]*r[1]-r[0]*l[1])),2*l[1]*r[1]
    slope=[max(0,a-b),a+b]
    lower=diff(left,right)
    upper=diff(fitlo,fithi)
    need(lower[0]*upper[1]<=upper[0]*lower[1],'witness lower bound')
    return slope,lower,upper
def calibrate(peak,block,row,ordinal):
    for j,(u,v) in enumerate(certificate(block)):
        a,b=peak[j][0]
        if u*b>v*a:peak[j]=[fraction(u,v),row,ordinal]
def exact_bounds(peaks):
    for t,(s,l,h) in peaks.items():
        need(l[0]==h[0] and s[0][0]*1000<=s[0][1]*13,'tight envelope')
    lower=peaks['b2'][1][0]
    # Check which tag determines the result using integer cross-products.
    a,b=lower
    need(all(a*y[1][0][1]>=b*y[1][0][0] for y in peaks.values()),'global requirement')
    need((987*a+1000*b-1)//(1000*b)==OFFSET,'integer intercept')
    return dict(peaks=peaks,rate_milli=13,intercept_ns=OFFSET)
def offset_bound(entry,exit_,upper):
    # Each warp may move in either direction and the earliest transformed entry becomes zero.
    lim=987*min(entry,exit_)-2000*OFFSET
    n=bisect_left(upper,(lim-2000*OFFSET+1012)//1013)
    return [n,lim,1013*upper[REP-1]+2000*OFFSET]
def records(folder):
    doc,report=base.source.extract(folder)
    need(doc['complete'] and report['source']==base.source.SOURCE and len(doc['rows'])==600,'archive')
    peaks={t:[[[0,1],0,0] for j in range(3)] for t in TAGS[:2]}
    lookup=defaultdict(list)
    shifts={k:{} for k in TAGS[:2]}
    for i,row in enumerate(doc['rows'][24:],24):
        label=row['tag']
        if label not in TAGS:continue
        width=int(label[1]);cap=doc['probe_capacity']['paired'][str(width)]
        need(cap*width==12 and row['phase']=='measure' and row['warps']==width,'configuration')
        need(row['mode']==(2 if label[0]=='t' else 3),'probe mode')
        locations,marks=base.decoder.records(row['markers'],width)
        groups=defaultdict(list);timing=[]
        for b,g in enumerate(locations):
            block=marks[width*b:width*b+width]
            if label[0]=='b':
                timing.append(intervals(block))
                calibrate(peaks[label],block,i,b)
            groups[g].append(block)
        need(len(groups)==170 and all(len(v)>cap for v in groups.values()),'all processors populated')
        need(all(0<=x<=s<e<=y for x,s,e,y,*_ in marks),'endpoints')
        if timing:shifts[label][i]=timing
        entry=min(sorted(min(x[0] for x in block) for block in group)[cap] for group in groups.values())
        first=[earliest(groups,cap,k) for k in (0,1)]
        low=sorted(x[2] for x in marks);hi=sorted(x[3] for x in marks)
        lookup[label,row['index']].append((i,low,hi,entry,first,row['wall_ns']))
    need(len(lookup)==24 and all(len(q)==8 for q in lookup.values()),'comparable sets')
    return shifts,lookup,exact_bounds(peaks)
def affine(shifts):
    summary={}
    for label,cases in shifts.items():
        need(len(cases)==48,'synchronization batches')
        raw=list(itertools.chain.from_iterable(cases.values()))
        grid=[]
        for rate in RATES:
            allr=sorted(radius(a,b,rate) for a,b in raw)
            high=sorted(max(radius(a,b,rate) for a,b in blocks) for blocks in cases.values())
            def counts(values):return [len(values)-bisect_right(values,p) for p in TOLERANCE]
            grid.append([rate,high[-1],counts(allr),counts(high)])
        errors=[]
        for idx,items in sorted(cases.items()):
            for a,b in items:
                p=radius(a,b,1)
                if p>32:errors.append([idx,a,b,p])
        summary[label]=dict(cases=len(cases),blocks=len(raw),grid=grid,fail=sorted(errors))
    return summary
def calculate(folder):
    shifts,lookup,profile=records(folder)
    scan=[]
    for (tag,index),rows in lookup.items():
        for i,low,hi,entry,first,wall in rows:
            peers=[q for q in rows if q[0]!=i]
            upper=list(map(max,zip(*(q[2] for q in peers))))
            need(len(upper)==8160,'positions')
            scan.append(dict(row=i,tag=tag,index=index,slow=wall>127000000,exit=low[0],admit=entry,
                    first=first,plain=anchored(entry,low[0],upper,0,0),wide=anchored(entry,low[0],upper,1,32),
                    offset=offset_bound(entry,low[0],upper),before=prior(low,hi,upper,first[0]) if first[0] is not None else None))
    return dict(source=base.source.SOURCE,reference=REP,thresholds=list(TOLERANCE),
        calibration=affine(shifts),envelope=profile,rows=sorted(scan,key=lambda v:v['row']),device=False)
def brief(q):
    rows=q['rows']
    focus=next(t for t in rows if t['row']==305)
    affected=[r for r in rows if r['before'] is not None]
    fail={k:dict(batches=len({v[0] for v in o['fail']}),blocks=len(o['fail']),radius=o['grid'][1][1]) for k,o in q['calibration'].items()}
    return dict(focus=focus,profile=q['envelope'],peers=[z['row'] for z in rows if z['tag']=='t2' and z['index']==3 and z['row']!=305],
        sets=len(rows),strict=sum(r['wide'][0]>0 for r in rows),many=sum(r['wide'][0]>=REP for r in rows),
        threshold=REP,fail=fail,affected=len(affected),overlap_lag=sum(r['before'][1]>0 for r in affected))
def check(q):
    z=brief(q)
    need(q['source']==base.source.SOURCE and q['device'] is False and len(q['rows'])==192,'identity')
    need(q['thresholds']==list(TOLERANCE) and q['reference']==REP and len(z['peers'])==7,'conventions')
    need([z[x] for x in ('strict','many','affected','overlap_lag')]==[3,1,20,15],'overlap and lag counts')
    need(len({r['row'] for r in q['rows']})==192 and set(Counter((r['tag'],r['index'])for r in q['rows']).values())=={8},'population')
    need(sum(v['blocks'] for v in q['calibration'].values())==293760,'block count')
    for label,info in q['calibration'].items():
        need([row[0] for row in info['grid']]==list(RATES),'rates')
        for _,maxp,blocks,cases in info['grid']:
            need(all((b==0)==(p>=maxp) and 0<=c<=b for p,b,c in zip(TOLERANCE,blocks,cases)),'threshold count')
        for r,a,b,p in info['fail']:need(radius(a,b,1)==p>32,'failure')
        need(len(info['fail'])==info['grid'][1][2][2] and z['fail'][label]['batches']==info['grid'][1][3][2],'combined count')
    need(q['envelope']==exact_bounds(q['envelope']['peaks']),'envelope')
    need([(v['row'],v['offset'][0]) for v in q['rows'] if v['offset'][0]>0]==[(305,680)],'conservative lead')
    for r in q['rows']:
        o=r['offset']
        need(o[1]==987*min(r['exit'],r['admit'])-2000*OFFSET and o[2]==1013*r['plain'][3]//100+2000*OFFSET
            and (o[0]>=REP)==(o[1]>o[2]),'re-anchored times')
        a,b=r['plain'],r['wide']
        need(a[1]==min(r['exit'],r['admit'])*100 and b[1]==a[1]*99//100-6400,'lead limit')
        need(b[2:]==[v*101//100+6400 for v in a[2:]] and 0<=b[0]<=a[0]<=8160,'anchor bounds')
        for n,end,start,rep in (a,b):
            need((n>0)==(start<end) and (n>=REP)==(rep<end),'ordered exits')
        if r['before'] is not None:
            n,h,d,l,t,x,y=r['before']
            need(0<=h<=n and (h>0)==(d>0) and l==y-x and 0<=t<r['first'][0],'same-position comparison')
    return q
def tests():
    # For small common offsets and per-warp rate changes, check all integral candidate p.
    n=0
    for a,b,r in itertools.product(range(1,19),range(1,19),RATES):
        need(radius(a,b,r)==next(p for p in range(10) if (100-r)*a-200*p<=(100+r)*b+200*p),'radius enumeration')
        n+=1
    return n
if __name__=='__main__':
    args=sys.argv[1:]
    target=HERE/'early_guard.json'
    if args==['--verify']:data=check(json.loads(target.read_bytes()))
    else:
        need(len(args)==2 and args[0] in ('--build','--replay'),'supply archive')
        data=check(calculate(Path(args[1])))
        raw=encode(data)+b'\n'
        if args[0]=='--build':
            with target.open('xb') as f:f.write(raw)
        need(raw==target.read_bytes(),'data')
    print('verified',tests(),brief(data))
