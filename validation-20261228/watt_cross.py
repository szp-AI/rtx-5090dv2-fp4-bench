"""Endpoint energy versus 1 Hz subsets of actual, denser PowerUsage polling.

For each elapsed second keep only queries completely inside that second.
Select the sample whose host query midpoint is closest to its center, breaking
ties in favor of the earlier one. Also bound all ways to choose one per second.
All arithmetic deciding the 5% rule uses integer millijoules. The two driver
interfaces need not be independent and this is not a wall-socket measurement.
"""
import sys,json,argparse
from pathlib import Path
from fractions import Fraction
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import read,need,save,number,encode,sha,NS,DURATION
from duration_profile import energy_brackets
LENGTHS=(20,60,300,1800)
def readings(samples,start,n):
    slots=[[] for _ in range(n)]
    for v in samples:
        a,b=v['e1_ns']-start,v['sample_ns']-start
        k=a//NS
        if 0<=k<n and b<=(k+1)*NS:
            need(0<=a<b,'power interval')
            milli=round(v['W']*1000)
            need(0<=milli<2000000 and abs(v['W']*1000-milli)<1e-4,'mW')
            slots[k].append((abs(a+b-(2*k+1)*NS),a,milli))
    need(all(slots),'missing complete second')
    return [(min(q[2] for q in slot),min(slot)[2],max(q[2] for q in slot),len(slot),min(slot)[0]) for slot in slots]
def scan(rows,ends,seconds):
    n=len(rows)
    need(0<seconds<=n and len(ends)==n+1,'alignment')
    worst=[None,None];counts=[0,0];paired=0
    total=[sum(r[j] for r in rows[:seconds]) for j in range(3)]
    for i in range(n-seconds+1):
        if i:
            for j in range(3):total[j]+=rows[i+seconds-1][j]-rows[i-1][j]
        a,b=ends[i];c,d=ends[i+seconds]
        need(0<=a<=b<=d and a<=c<=d,'endpoints')
        x,y=c-b,d-a
        if x<=0:continue
        paired+=1
        # Supremum of |P/E - 1| over the two intervals occurs at
        # (smallest P, largest E) or (largest P, smallest E).
        for j,(lo,hi) in enumerate([(total[1],total[1]),(total[0],total[2])]):
            error=max(Fraction(abs(lo-y),y),Fraction(abs(hi-x),x))
            counts[j]+=int(error*20<=1)
            if worst[j] is None or error>worst[j]:worst[j]=error
    return dict(seconds=seconds,windows=n+1-seconds,positive_ranges=paired,within_5pct=counts,
                worst_fraction=[None if v is None else [v.numerator,v.denominator] for v in worst])
def derive(d,record):
    need(d['mode']=='duration' and d['complete'] is True and sha(encode(d))==record['artifact'] and
        d['elapsed_ns']==record['elapsed_ns']>=DURATION,'source')
    data=d['samples'];start=d['origin_ns'];n=1800
    rows=readings(data,start,n)
    ends=energy_brackets(data,[start+k*NS for k in range(n+1)])
    return dict(schema='watt-cross/1',source=record['artifact'],seconds=n,
        readings=[min(v[3] for v in rows),max(v[3] for v in rows)],maximum_offset_x2_ns=max(v[4] for v in rows),
        integral_mJ=[sum(v[j] for v in rows) for j in range(3)],
        counter_mJ=[ends[n][0]-ends[0][1],ends[n][1]-ends[0][0]],
        ranges=[scan(rows,ends,t) for t in LENGTHS])
def verify(doc,record,profile):
    need(doc['schema']=='watt-cross/1' and doc['source']==record['artifact']==profile['source'] and
         doc['seconds']==1800 and doc['counter_mJ']==profile['minute_energy_mJ'],'binding')
    low,high=doc['readings'];offset=doc['maximum_offset_x2_ns']
    x,y=doc['counter_mJ'];a,b,c=doc['integral_mJ']
    need(all(number(j) for j in (low,high,offset,a,b,c,x,y)) and 0<low<=high and offset<=NS and
         0<x<=y and 0<=a<=b<=c<1800*2000000 and len(doc['ranges'])==len(LENGTHS),'limits')
    results=[]
    for k,r in zip(LENGTHS,doc['ranges']):
        n,m,j=r['windows'],r['positive_ranges'],r['seconds']
        one,two=r['within_5pct'];ratios=r['worst_fraction']
        need(all(number(t) for t in (n,m,j,one,two)) and j==k and n==1801-k and
             0<=two<=one<=m<=n and len(ratios)==2,'census')
        norms=[]
        for count,v in zip((one,two),ratios):
            need((v is None)==(m==0),'energy evidence')
            if not m:norms.append(None);continue
            p,q=v
            need(number(p) and number(q) and q>0 and (20*p<=q)==(count==m),'threshold')
            norms.append(Fraction(p,q))
        need(not m or norms[0]<=norms[1],'envelope order')
        if k==1800:
            need(m==1 and norms==[max(Fraction(abs(b-y),y),Fraction(abs(b-x),x)),
                                    max(Fraction(abs(a-y),y),Fraction(abs(c-x),x))],'whole interval')
        results.append(dict(seconds=j,windows=n,positive=m,midpoint_ok=one,all_choices_ok=two,
                worst_pct=[None if v is None else float(100*v) for v in norms]))
    return dict(counter_W=[x/1800000,y/1800000],integral_W=[v/1800000 for v in (a,b,c)],
        observations_per_s=[low,high],max_offset_ms=offset/2000000,ranges=results)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path)
    opt=p.parse_args();out=root/'watt_cross.json'
    record=read(root/'gpu_run.json');profile=read(root/'duration_profile.json')
    if opt.source:
        result=derive(read(opt.source/'run.json.gz'),record)
        verify(result,record,profile)
        if not out.exists():save(out,result,False)
        need(encode(read(out))==encode(result),'published summary')
    print(json.dumps(verify(read(out),record,profile),indent=2,allow_nan=False))

