"""Sensitivity of a 24 h receipt count to observed clock corrections.
Only a numerical export supplied by the operator is read. No account or event-log access.
"""
from pathlib import Path
import sys,json,csv,gzip,bisect
from collections import Counter
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent)]
UNIT=10_000_000
DAY=86400
WIDTH=DAY*UNIT
TRIALS=[0,50,1000,2000,5000,30000,60000]
JUMP=50*UNIT//1000
def need(v,msg):
    if not v:raise ValueError(msg)
def integer(x):
    return type(x)is int and abs(x)<2**53
def read(p):
    b=p.read_bytes()
    return json.loads(gzip.decompress(b) if p.suffix=='.gz' else b)
def exactly(b,n):
    need(b%n==0,'tick alignment')
    return b//n
def segments(events,duration):
    """An elapsed coordinate u reports wall u+offset on each segment.
    Endpoints are closed, so ambiguity is retained on both sides of a jump.
    """
    begin=offset=0;out=[]
    for a,b in events:
        need(integer(a) and integer(b) and 0<a<duration*UNIT and 0<b<duration*UNIT
             and begin<=a,'event sequence')
        out.append((begin,a,offset));offset+=b-a;begin=b
    out.append((begin,duration*UNIT,offset))
    need(all(x[1]-x[2]==y[0]-y[2] for x,y in zip(out,out[1:])),'elapsed continuity')
    return out
def locate(s,track):
    low=[];high=[]
    for begin,stop,offset in track:
        if s+UNIT<begin or s>stop:continue
        low.append(max(s,begin)-offset)
        high.append(min(s+UNIT,stop)-offset)
    need(low,'wall interval unavailable')
    return min(low),max(high),len(low)>1
def peak(entries,first,last):
    """Maximum number of [a,b) covering a common real point, ties simultaneous."""
    need(integer(first) and integer(last) and first<=last,'span')
    book=Counter()
    for l,r in entries:
        if l>=r or l>last or r<=first:continue
        book[max(l,first)]+=1
        book[r]-=1
    best=active=0
    for mark in sorted(book):
        if mark>last:break
        active+=book[mark];best=max(best,active)
    return best
def envelope(intervals,start,end,e):
    a=start+UNIT+e;b=end-WIDTH-e
    # All admissible starting points s satisfy s < receipt <= s + WIDTH.
    certain=peak(((hi+e-WIDTH,lo-e) for lo,hi in intervals),a,b)
    possible=peak(((lo-e-WIDTH,hi+e) for lo,hi in intervals),a,b)
    need(certain<=possible,'peak band')
    return [certain,possible]
def fixed(intervals,begin,e):
    a,b=begin
    lower=sum(lo-e>b and hi+e<=a+WIDTH for lo,hi in intervals)
    upper=sum(hi+e>a and lo-e<=b+WIDTH for lo,hi in intervals)
    return [lower,upper]
def shortest(pairs,count):
    """Shortest integer tick width that puts count intervals inside a sliding window.
    Each pair is (bound used at right, bound used at left). Swap to require total containment.
    """
    import heapq
    require_count=integer(count) and 1<=count<=len(pairs)
    need(require_count,'feasible receipt count')
    heap=[];best=None
    for right,left in sorted(pairs):
        if len(heap)<count:heapq.heappush(heap,left)
        else:heapq.heappushpop(heap,left)
        if len(heap)==count:
            size=max(1,right-heap[0]+1)
            if best is None or size<best:best=size
    return best
def span_bounds(bands,n):
    low=shortest(bands,n)
    high=shortest([(y,x) for x,y in bands],n)
    need(low<=high,'interval order')
    return dict(receipts=n,minimum_possible_ticks=low,fixed_subset_ticks=high,
             extra_each_needed_ticks=max(0,(low-WIDTH+1)//2))
def numeric(events,duration,ok,starts):
    track=segments(events,duration)
    need(all(integer(t) and 0<t<duration for t in ok) and sorted(ok)==ok,'confirmed receipts')
    all_times=[locate(t*UNIT,track)for t in ok]
    bands=[v[:2]for v in all_times]
    modeled_stop=duration*UNIT-track[-1][2]
    fixed_days=[]
    for l in starts:
        a,b=l*UNIT,(l+DAY)*UNIT
        need(integer(l) and 61<=l and l+DAY+61<duration,'fixed anchor')
        lo,hi,duplicate=locate(a,track)
        fin,top,ambiguous=locate(b,track)
        need(not duplicate and not ambiguous and hi-lo==top-fin==UNIT,'anchor away from jump')
        rows=[(x,y)for x,y in events if min(x,y)>a and max(x,y)<b]
        net=sum(y-x for x,y in rows)
        need(fin-lo==WIDTH-net,'duration change')
        count=bisect.bisect_right(ok,l+DAY)-bisect.bisect_right(ok,l)
        fixed_days.append(dict(utc=count,events=len(rows),net_ticks=net,
            on_boundary=sum(t==l+DAY for t in ok),
            elapsed=[fixed(bands,(lo,hi),v*10000) for v in TRIALS]))
    return dict(corrected_ticks=track[-1][2],events=len(events),
       negative=sum(y<x for x,y in events),positive=sum(y>x for x,y in events),
       large=sum(abs(y-x)>JUMP for x,y in events),receipts=len(ok),ambiguous=sum(z for _,_,z in all_times),
       target_span=span_bounds(bands,3837),extra_ms=TRIALS,fixed=fixed_days,continuous=[envelope(bands,0,modeled_stop,e*10000) for e in TRIALS])
def records(root):
    import transition224 as t
    start,early,ref=t.origins(root)
    first=early['binding']['epoch']
    before=read(root/'session_end.json.gz')
    need(before['original']==t.sha(t.encode(early)),'original ledger')
    stage=root/'jan_meter'
    if not (stage/'endpoint.json').exists():stage=stage/'snapshots/h0'
    p=read(stage/'plan.json')
    q=read(stage/'mining.json.gz')
    stop=p['first']
    allp=t.old.stitch(early['parts'][:-1]+[before['tail']],q['parts'],ref-first)
    log=t.pr.Log(dict(schema=early['schema'],unit=early['unit'],parts=allp))
    base=first+log.left
    need(stop+1<log.right+first,'journal support')
    receipts=[e[0]+first-base for v in log.supported for e in v['outcomes'] if log.left<e[0]<stop-first]
    need(not any(e[0]==stop-first for v in log.supported for e in v['outcomes']),'no truncated last second')
    plan=read(root/'after224/closed/plan.json')
    starts=[first+t.pr.fixed.OFFSETS[0],start]+[l for l,r in plan['windows']]
    shifts=read(root/'clockjoin/events.json')
    need(shifts['unit']==UNIT and shifts['duration']==stop-base,'relative clock file')
    events=[(r['old'],r['new'])for r in shifts['events']]
    return base,events,stop-base,receipts,[x-base for x in starts],p
def meter_pairs(root,base,events):
    live=(root/'histextra.power.csv').is_file()
    obs=root/'observe224'
    if live:obs=obs/'snapshots/h9'
    streams=[]
    for folder in ['first','second','recovery','follow/meter','observation']:
        if folder=='observation':f=obs/'meter'
        elif live and folder=='second':f=root/'continuous_power'
        else:f=root/folder
        def file(suffix):
            return root/('histextra.'+suffix) if live and folder=='first' else f/suffix
        meta=read(file('method.json'));delta=exactly(meta['utc_origin_ns'],100)-base*UNIT
        with file('power.csv').open('r',encoding='ascii',newline='') as src:
            rows=[(delta+exactly(int(v['wall_delta_ns']),100),exactly(int(v['exit_ns']),100))
                  for v in csv.DictReader(src)]
        need(len(rows)>1 and all(y[1]>x[1] for x,y in zip(rows,rows[1:])),'sample sequence')
        l,r=rows[0][0],rows[-1][0]
        need(0<l<r,'trace span')
        whole=[(a,b)for a,b in events if l<min(a,b) and max(a,b)<r]
        expected=sum(b-a for a,b in whole)
        large=[(a,b)for a,b in whole if abs(b-a)>JUMP]
        cuts=[(x,w,(w-x)-(z-y))for (x,y),(w,z)in zip(rows,rows[1:]) if abs((w-x)-(z-y))>JUMP]
        need(len(large)==len(cuts),'unpaired jumps')
        diffs=[]
        for (a,b),(x,w,c) in zip(large,cuts):
            need(0<=a-x<=2*UNIT and 0<=w-b<=2*UNIT,'time and meter brackets')
            diffs.append(abs((b-a)-c))
        streams.append(dict(samples=len(rows),observed=len(cuts),logged=len(large),
            max_jump_residual_ticks=max(diffs,default=0),
            endpoint_residual_ticks=(r-l)-(rows[-1][1]-rows[0][1])-expected))
    return streams
def analyze(root):
    base,ev,seconds,receipts,anchors,p=records(root)
    summary=numeric(ev,seconds,receipts,anchors)
    meters=meter_pairs(root,base,ev)
    a=(p['origin']-base)*UNIT
    b=exactly(p['declared_ns'],100)-base*UNIT
    jumps=sum(y-x for x,y in ev if min(x,y)>a and max(x,y)<b)
    summary.update(meters=meters,process_drift_s=p['initial_uptime_deviation_s'],post_switch_ticks=jumps,
                   seconds_per_day=DAY,minimum=3837,hash_units='2^53',provider=None)
    return summary
if __name__=='__main__':
    need(len(sys.argv)==2,'numeric records directory')
    q=analyze(Path(sys.argv[1]))
    need(q==read(HERE/'clock_span.json'),'counts')
    print('Interior windows, clock steps, controls',q['continuous'],q['events'],len(q['meters']))
