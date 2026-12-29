"""Conservative enclosing intervals for one recorded stream. Offline, integer time.
The host proof does not use a GPU clock. The CUDA-service bound is conditional
on the stated lower duration tolerance. Do not extrapolate either to another run.
"""
from pathlib import Path
from bisect import bisect_left
from itertools import accumulate
from hashlib import sha256
import gzip,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from q0proof import audit,require,dump,is_u,UNIT,WORDS,NS
PS=10**12
MS=10**9
GOAL=3352
WIDTHS=[50,100,125,150,200,250,500,1000,5000,10000,30000,60000,300000,600000,1800000]
PPM=[0,1000,50000,100000,200000,300000]
def ceil(a,b):return -(-a//b)
def bound(k):
    return {'most_credited_launches':k,'maximum_goal_ns':ceil(UNIT*k,GOAL*1000)}
def total_time(ticks):
    # P[j] - P[i+1] = sum strictly between jobs i and j.
    prefix=[0,*accumulate(ticks)];n=len(ticks)
    high=[];best=1
    for j in range(1,n):
        value=GOAL*prefix[j]-j*UNIT
        high.append(max(high[-1],value) if high else value)
        # Candidate left boundary i must have a high enough value at i+1.
        i=bisect_left(high,value-2*UNIT)
        best=max(best,j-i+1)
    return prefix,bound(best)
def touch(left,right):
    # For most favorable i <= j, count the full operations of both
    # endpoint jobs, even when just a small part touches the interval.
    require(len(left)==len(right)>0,'bounds')
    most=0;high=[]
    for j,(r,d) in enumerate(zip(left,right)):
        require(0<=r<=d and (j==0 or (left[j-1]<=r and right[j-1]<=d)),'bracket order')
        now=GOAL*d-j*UNIT
        high.append(max(high[-1],now) if high else now)
        # r[j] - d[i] <= (j+1-i)*UNIT/GOAL
        i=bisect_left(high,GOAL*r-(j+1)*UNIT)
        most=max(most,j+1-i)
    return bound(most)
def columns(data):
    # b = encoded rounded DOWN, d = receipt rounded UP.
    # g = signed rounded DOWN, its enclosure uses a further 1 ms.
    rows=[];b=0
    for v in data:
        require(len(v)==4 and all(is_u(x) for x in v),'nonnegative deltas')
        delta,receipt,sign,kernel=v;b+=delta
        require(0<kernel<NS and receipt>0 and sign+1>=receipt,'coarse clocks')
        rows.append((b,b+receipt,b+sign,kernel))
    return list(zip(*rows))
def local(rows):
    out=[];prev=0
    for v in rows:
        b=v[1]//10**6
        out.append([b-prev,ceil(v[4],10**6)-b,v[6]//10**6-b,v[8]])
        prev=b
    return out
def targets(delta):
    return max(0,delta*999-2*10**6)
def max_jobs(r,d,length):
    k=0
    for j,x in enumerate(r):
        k=max(k,j+1-bisect_left(d,x-length,0,j+1))
    return k
def services(prefix,length):
    return max(j+1-bisect_left(prefix,prefix[j]-length,1,j+2)+1 for j in range(len(prefix)-1))
def report(data,elapsed,mode):
    require(mode in ('pilot','duration') and is_u(elapsed) and 0<elapsed<=1900*NS,'scope')
    n=len(data)
    require(0<n<=172160 and n%16==0 and (elapsed>=1800*NS if mode=='duration' else n<=4096),'volume')
    b,d,s,v=columns(data);T=elapsed*1000
    require(d[-1]*MS<=T+MS and s[-1]*MS<=T,'release beyond end')
    begin=[t*MS for t in b];end=[min(t*MS,T) for t in d]
    lo=[t*MS for t in s];hi=[min(t+MS,T) for t in lo]
    host=touch(begin,end);sign=touch(lo,hi)
    for i in range(3,n):require(d[i-3]<=b[i]+1,'flight')
    for i in range(6,n):require(s[i-6]<=b[i],'ring')
    service=[targets(x) for x in v]
    starts=[];t=0
    for i,x in enumerate(service):
        starts.append(max(t,begin[i]-MS))
        t=starts[-1]+x
        require(t<=end[i]+MS,'no feasible compute serial order')
    prefix,clock=total_time(service)
    windows=[]
    for width in WIDTHS:
        length=width*MS
        if length>T:break
        jobs=[max_jobs(begin,end,length),max_jobs(lo,hi,length),services(prefix,length)]
        windows.append(dict(width_ms=width,host=jobs[0],signed=jobs[1],service=jobs[2],
           host_TOPS=jobs[0]*UNIT/length,signed_TOPS=jobs[1]*UNIT/length,service_TOPS=jobs[2]*UNIT/length,
           below_goal=[k*UNIT<GOAL*length for k in jobs]))
    sensitivity=[]
    for ppm in PPM:
        series=[(max(0,x*(1000000-ppm)//1000-2*10**6) if ppm else x*1000) for x in v]
        cumulative,m=total_time(series);ps=cumulative[-1]
        sensitivity.append(dict(ppm=ppm,subtract_ns=2000 if ppm else 0,ps=ps,tops=n*UNIT/ps if ps else None,**m))
    require(clock['maximum_goal_ns']==sensitivity[1]['maximum_goal_ns'],'bound disagreement')
    minutes=[]
    for at in range(0,elapsed,60*NS):
        edge=min(elapsed,at+60*NS)
        # A right-open coarse bin over floor-rounded signed times.
        # Include the final endpoint in the last bin if it falls in this bin.
        left=bisect_left(s,at//10**6)
        right=bisect_left(s,edge//10**6) if edge<elapsed else n
        minutes.append([edge-at,right-left,sum(v[left:right])])
    require(sum(q[1] for q in minutes)==n and sum(q[2] for q in minutes)==sum(v),'time partition')
    return dict(shots=n,mode=mode,ops=str(n*UNIT),words=n*WORDS,elapsed_ns=elapsed,event_ns=sum(v),
        required=ceil(T*GOAL,UNIT),full_TOPS=n*UNIT/T,event_TOPS=n*UNIT/(sum(v)*1000),
        hits_rate=n*UNIT>=T*GOAL,fastest_ns=min(v),slowest_ns=max(v),
        host_bound=host,signed_bound=sign,service_bound=clock,widths=windows,sensitivity=sensitivity,
        minute_floor=minutes,ms_quantization=1,absolute_limit_claim=False)
def encode_files(destination,data,t,mode):
    result=report(data,t,mode)
    chunks=[]
    for i in range(0,len(data),8192):
        blob=gzip.compress(dump(data[i:i+8192]),mtime=0)
        name='bands%02d.json.gz'%(i//8192)
        with (destination/name).open('xb') as out:out.write(blob)
        chunks.append(dict(name=name,sha256=sha256(blob).hexdigest()))
    with (destination/'ceilings.json').open('xb') as out:out.write(dump(dict(chunks=chunks,calculated=result))+b'\n')
    return result
def review(folder):
    source=json.loads((folder/'ceilings.json').read_bytes())
    require(set(source)=={'chunks','calculated'} and 1<=len(source['chunks'])<=22,'schema')
    data=[]
    for i,row in enumerate(source['chunks']):
        require(row['name']=='bands%02d.json.gz'%i and len(data)==8192*i,'part order')
        raw=(folder/row['name']).read_bytes()
        require(sha256(raw).hexdigest()==row['sha256'],'part identity')
        part=gzip.decompress(raw);batch=json.loads(part)
        require(dump(batch)==part and 0<len(batch)<=8192,'part')
        data.extend(batch)
    x=source['calculated']
    result=report(data,x['elapsed_ns'],x['mode'])
    require(dump(result)==dump(x),'calculated bounds')
    return result
def main():
    if len(sys.argv)==6 and sys.argv[1]=='--local':
        path,a,b,dest=map(Path,sys.argv[2:])
        d,rows,info=audit(path,[a,b])
        dest.mkdir(exist_ok=False)
        x=encode_files(dest,local(rows),d['elapsed_ns'],d['mode'])
        require(x==review(dest),'readback')
        require(x['words']==info['receipts']['checked_words'],'word match')
        (dest/'summary.json').write_bytes(dump(info)+b'\n')
        from ledger66 import write
        write(dest,d,info,x)
    else:
        require(len(sys.argv)<3,'supply folder or --local RUN PRE1 PRE2 NEW_DIRECTORY')
        x=review(Path(sys.argv[1]) if sys.argv[1:] else HERE)
    print(dump({k:x[k] for k in 'mode shots elapsed_ns full_TOPS event_TOPS host_bound signed_bound service_bound'.split()}).decode())
if __name__=='__main__':main()
