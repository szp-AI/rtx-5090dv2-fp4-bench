"""Assess receipt timing on the three non-overlapping R121 days.
Closed timestamp bands, open-left windows. No pool, clock or device access.
"""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
PUBLIC=HERE if (HERE/'clock_span.py').exists() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(PUBLIC),str(PUBLIC.parent)]
from clock_span import segments,locate,read,peak,need,integer,UNIT
import prl_span as ps
from stream_protocol import encode

N=3*86400
WORK=2**53
PER_TICK=400*10**12//UNIT
PAD=[0,78956,78957,100000,500000,UNIT,2*UNIT,5*UNIT,30*UNIT,60*UNIT]
WIDTHS=[2522,2700,3600,86400]
CASES=[[2654,6,1],[2697,11,7],[2747,5,15]]
def valid(b):
    need(all(integer(x) and integer(y) and x<=y for x,y in b) and
         all(l<=u and h<=v for (l,h),(u,v) in zip(b,b[1:])),'ordered timestamp bounds')

def longest(left,right,work=WORK,per=PER_TICK):
    """Largest k with right[j]-left[i] strictly below k*work/per.
    Because both bounds are ordered, taking consecutive receipts suffices.
    Eligibility of a duration is NOT monotone. Keep only record-low starts.
    """
    need(integer(per) and per>0 and type(work)is int and work>0 and len(left)==len(right)
         and all(integer(x) for row in (left,right) for x in row)
         and all(u<=v for row in (left,right) for u,v in zip(row,row[1:])),'bounds or scale')
    store=[]
    for i,x in enumerate(left):
        z=i*work-x*per
        if not store or z<store[-1][0]:store.append((z,i))
    best=0
    for j in reversed(range(len(right))):
        limit=(j+1)*work-right[j]*per
        while store and store[-1][0]<limit:
            _,i=store.pop()
            best=max(best,j+1-i)
    return best

def tight(left,right,k):
    need(0<k<=len(left)==len(right),'selected count')
    return min(r-l for l,r in zip(left,right[k-1:]))
def check_witness(left,right,k,end):
    # An interior witness suffices for the optimum obtained without end caps.
    w=k*WORK
    need(0<w<=end*PER_TICK and any(max(0,r*PER_TICK-w)<min(l*PER_TICK,end*PER_TICK-w)
          for l,r in zip(left,right[k-1:])),'bounded witness')
def examine(b,elapsed):
    valid(b)
    need(integer(elapsed) and elapsed>86400*UNIT,'elapsed')
    results=[]
    for pad in PAD:
        lo=[x-pad for x,y in b];hi=[y+pad for x,y in b]
        rows=[]
        for left,right in ((lo,hi),(hi,lo)):
            k=longest(left,right)
            check_witness(left,right,k,elapsed)
            values=[peak(((r-w*UNIT,l)for l,r in zip(left,right)),0,elapsed-w*UNIT) for w in WIDTHS]
            rows.append([k,*values])
        need(all(x<=y for x,y in zip(*rows)),'certainty')
        results.append(dict(pad_ticks=pad,contained=rows[0],possible=rows[1]))
    return results

def source(root):
    import transition224 as t
    j=root/'jan_meter'
    if not (j/'endpoint.json').exists():j=j/'snapshots/h2'
    start,prev,ref=t.origins(root)
    raw=read(j/'mining.json.gz')
    log=t.rb.validate_prior(prev,raw,ref,start)
    session=read(root/'after224/closed/plan.json')['epoch']-ref
    old=[x for x in log.parts if x['version']=='2.23.0' and x['last']==session]
    need(len(old)==1,'R94 origin')
    a=old[0]['first'];end=a+N
    need(a+ref==start+198 and session==a+30687 and end<log.right,'R121 span')
    reports=[]
    for b in range(a,end,86400):
        rec=log.interval(b,b+86400)
        need(not rec['unconfirmed'] and not rec['invalid'],'closed outcomes')
        reports.append([rec['confirmed'],rec['stale'],rec['errors']])
    need(reports==CASES,'public daily controls')
    return log,a

def summary(root):
    log,a=source(root)
    stamps=[t-a for v in log.supported for t,*_ in v['outcomes'] if a<t<=a+N]
    c=read(root/'steady/clock_fields-0.json')
    need(c['duration']==N and c['unit']==UNIT,'clock source')
    seq=[(d['old'],d['new']) for d in c['events']]
    tr=segments(seq,N)
    elapsed=N*UNIT-tr[-1][2]
    mapped=[locate(t*UNIT,tr)for t in stamps]
    b=[p[:2]for p in mapped]
    values=examine(b,elapsed)
    lo,hi=map(list,zip(*b))
    integer_s=ps.longest(stamps,N);row=ps.count(stamps,N,integer_s)
    need(row==[2522,112,256679,1,112] and len(b)==8098,'R121 witness')
    k=row[1]
    starts=[t-1 for t,u in zip(stamps,stamps[k-1:])if u-t+1<=integer_s]
    need(len(starts)==1,'integer witness')
    x=a+starts[0];y=x+integer_s
    hit=log.interval(x,y)
    need(hit['confirmed']==k and hit['meter_seconds']==integer_s and hit['area_tenths']==7226670,'witness work')
    minimum=tight(lo,hi,k)
    need(minimum==integer_s*UNIT and values[0]['contained'][0]==values[0]['possible'][0]==k,'containment checks')
    adjusted=tr[-1][2]
    return dict(schema='receipt-resolution-1',seconds=N,daily=CASES,receipts=len(b),events=len(seq),
        ambiguous=sum(z for _,_,z in mapped),correction_ticks=adjusted,work=str(WORK),per_tick=PER_TICK,
        tick_hz=UNIT,integer=row,display_area_tenths=hit['area_tenths'],min_full_span_ticks=minimum,
        min_possible_span_ticks=tight(hi,lo,k),last_pad_ticks=((k*WORK-1)//PER_TICK-minimum)//2,
        widths_s=WIDTHS,bands=values,payout=None)

if __name__=='__main__':
    r=summary(Path(sys.argv[1]))
    out=HERE/'receipt_resolution.json'
    raw=encode(r)+b'\n'
    if sys.argv[2:]==['--write']:
        with out.open('xb') as f:f.write(raw)
    need(raw==out.read_bytes(),'replay')
    print('timing margin in ticks per end',r['last_pad_ticks'],[(z['contained'][0],z['possible'][0])for z in r['bands']])
