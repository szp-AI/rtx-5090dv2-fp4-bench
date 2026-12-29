"""Upper bounds on credited sparse work in arbitrary intervals of one GPU run.

Encoding is finished before a launch is submitted, and host receipt follows a
synchronized device return. For a conservative upper bound, grant ALL the work
of every launch whose outer interval could even touch the window. Do not use
event clock rates, kernel estimates, thread frequencies or partial intervals.
"""
from pathlib import Path
from bisect import bisect_left
import argparse,sys,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import NS,OPS,GOAL,number,read,sha,encode,save,need,tops
import contiguous
RATE=GOAL*1000
PAD=(0,1_000_000,5_000_000,20_000_000)
SECONDS=(1,5,10,60,300,1800)
def endpoints(rows,total):
    need(number(total) and total and rows,'time series')
    starts=[];ends=[]
    for v in rows:
        need(len(v)==10 and all(number(y) for y in v) and
             0<=v[0]<v[1]<=v[2]<=v[3]<=v[4]<=v[5]<=v[6]<=total,'outer bounds')
        starts.append(v[1]);ends.append(v[4])
    need(starts==sorted(starts) and ends==sorted(ends),'ordered outer endpoints')
    return starts,ends
def bounds(starts,ends,width,fuzz=0):
    """Maximum number touching a window of exact width. Equality grants credit."""
    left=0;peak=0
    for right,t in enumerate(starts):
        while ends[left]+width+2*fuzz<t:left+=1
        peak=max(peak,right-left+1)
    return peak
def longest(starts,ends,fuzz=0,work=OPS,rate=RATE):
    """Find the greatest possible number of launches in ANY competitive window.

    If i through j might touch a competitive window of width T, then
      starts[j] - ends[i] - 2*fuzz <= T <= work*(j-i+1)/rate.
    The earliest index satisfying that inequality for each j is the first
    qualifying prefix maximum. This checks all lengths, including >=30 min.
    """
    need(number(fuzz) and number(work) and work>0 and number(rate) and rate>0 and
         len(starts)==len(ends)>0,'envelope inputs')
    prefix=[];best=0
    for j,(a,b) in enumerate(zip(starts,ends)):
        need(number(a) and number(b) and a<=b and
            (j==0 or (starts[j-1]<=a and ends[j-1]<=b)),'ordered')
        y=rate*(b+fuzz)-j*work
        prefix.append(max(y,prefix[-1]) if prefix else y)
        x=rate*(a-fuzz)-(j+1)*work
        i=bisect_left(prefix,x)
        need(i<=j,'self intersection')
        best=max(best,j+1-i)
    # For all longer sequences, independently track the least deficit in
    # integer operation counts. No value when the bound covers every shot.
    margin=None
    for j in range(best,len(starts)):
        v=rate*(starts[j]-fuzz)-(j+1)*work-prefix[j-best]
        need(v>0,'uncovered sequence')
        if margin is None or v<margin:margin=v
    return dict(max_possible_launches=best,excluded_from_ns=best*work//rate+1,
                min_deficit_ops_for_larger_counts=None if margin is None else str(margin))
def derive(rows,record):
    check=contiguous.check(record)
    need(check['mode']=='duration' and len(rows)==record['n'] and
        sha(encode(rows))==record['times'],'verified source')
    starts,ends=endpoints(rows,record['elapsed_ns'])
    cases=[]
    for pad in PAD:
        result=longest(starts,ends,pad)
        hits=[bounds(starts,ends,t*NS,pad) for t in SECONDS]
        cases.append(dict(tolerance_per_endpoint_ns=pad,overlap_counts=hits,**result))
    return dict(version=1,times=record['times'],seconds=list(SECONDS),cases=cases)
def verify(doc,record):
    need(doc['version']==1 and doc['times']==record['times'] and doc['seconds']==list(SECONDS) and
         len(doc['cases'])==len(PAD) and record['mode']=='duration','identity')
    previous=[0]*len(SECONDS);last=0;out=[]
    for k,c in zip(PAD,doc['cases']):
        counts=c['overlap_counts'];n=c['max_possible_launches']
        need(c['tolerance_per_endpoint_ns']==k and len(counts)==len(SECONDS) and sorted(counts)==counts and
             all(number(x) and y<=x<=record['n'] and x>0 for x,y in zip(counts,previous)),'window counts')
        need(number(n) and max(last,1)<=n<=record['n'],'feasible count')
        limit=c['excluded_from_ns'];gap=c['min_deficit_ops_for_larger_counts']
        need(number(limit) and (limit-1)*RATE<=n*OPS<limit*RATE and
            ((gap is None and n==record['n']) or
             (n<record['n'] and type(gap) is str and gap.isdecimal() and int(gap)>0)),'inequality')
        for t,h in zip(SECONDS,counts):
            if t*NS*RATE>=n*OPS:need(h>=n,'cover relation')
            if h*OPS>=t*NS*RATE:need(n>=h,'eligible width')
        previous=counts;last=n
        out.append(dict(pad_ms=k/1e6,excluded_from_ms=limit/1e6,possible_count=n,
                        upper_tops=[tops(x,t*NS) for x,t in zip(counts,SECONDS)]))
    return out
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--source',type=Path)
    arg=a.parse_args();f=root/'work_envelope.json';record=read(root/'gpu_run.json')
    if arg.source:
        doc=derive(read(arg.source/'times.json.gz'),record);verify(doc,record)
        if not f.exists():save(f,doc,False)
        need(encode(doc)==encode(read(f)),'changed aggregate')
    print(json.dumps(verify(read(f),record),indent=2,allow_nan=False))

