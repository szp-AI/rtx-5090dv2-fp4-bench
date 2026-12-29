"""Whole completed 24 h windows, including cross-version and downtime spans.
Publish frequency tables only, with no ordering of windows or individual records.
"""
from pathlib import Path
from collections import Counter
import sys,json,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from prl_review import DAY,TARGET,WORK,Log,rate,rolling
from prl_day import verify as verify_days
from stream_protocol import read,need,number,encode,sha,save
KINDS=('confirmed','accepted','all_replies')
def histogram(times,l,r,width):
    first=l+width;need(width>0 and r>=first,'limits')
    change=Counter({first:0,r+1:0})
    for t in times:
        if t<=l or t>r:continue
        change[max(t,first)]+=1;change[min(r+1,t+width)]-=1
    v=0;last=first;freq=Counter()
    for k in sorted(change):
        if k>last:freq[v]+=k-last
        v+=change[k];last=k
    need(v==0 and sum(freq.values())==r-first+1,'window cardinality')
    return [min(freq),[freq[t] for t in range(min(freq),max(freq)+1)]]
def derive(log,base):
    left,right=log.left,log.right
    need(log.interval(base['plan']['fixed'],base['plan']['fixed']+DAY)['confirmed']==verify_days(base)['fixed']['confirmed'],'fixed identity')
    seq=[[v[0] for p in log.supported for v in p['outcomes']],
         [v[0] for v in log.events if v[1]=='ok'],
         [v[0] for v in log.events if v[1] in ('ok','stale','invalid')]]
    rows={k:histogram(v,left,right,DAY) for k,v in zip(KINDS,seq)}
    for k,p in zip(KINDS,[log.supported,log.parts]):
        measured=rolling(p,left,right)
        first,v=rows[k]
        need([first,len(v)+first-1,sum(v)]==[measured[n] for n in ('minimum','maximum','windows')],'alternative count')
    return dict(schema='all-completed-windows/1',day_digest=sha(encode(base)),seconds=right-left,unit=WORK,groups=rows)
def stats(row):
    first,counts=row
    need(number(first) and counts and all(number(n) for n in counts) and counts[0]*counts[-1]>0,'histogram')
    windows=sum(counts);best=first+len(counts)-1
    cumulative=0;median=None
    for i,n in enumerate(counts):
        cumulative+=n
        if 2*cumulative>=windows and median is None:median=first+i
    return dict(windows=windows,minimum=first,median=median,maximum=best,
        maximum_th=rate(best),at_maximum=counts[-1],pass_count=sum(counts[max(TARGET-first,0):]))
def verify(d,base):
    verify_days(base)
    need(d['schema']=='all-completed-windows/1' and d['unit']==WORK and d['day_digest']==sha(encode(base))
        and number(d['seconds']) and d['seconds']>=DAY and set(d['groups'])==set(KINDS),'evidence')
    info={k:stats(d['groups'][k]) for k in KINDS}
    need(all(x['windows']==d['seconds']-DAY+1 for x in info.values()),'coverage')
    # Pointwise nesting of workload totals implies stochastic ordering.
    unrolled=[]
    for k in KINDS:
        low,freq=d['groups'][k];s=0;dist={}
        for j,v in enumerate(freq,low):
            s+=v;dist[j]=s
        unrolled.append((low,dist))
    for x in range(min(v['minimum'] for v in info.values()),max(v['maximum'] for v in info.values())+1):
        a,b,c=[0 if x<lo else f.get(x,info['confirmed']['windows']) for lo,f in unrolled]
        need(a>=b>=c,'quantile ordering')
    for row in base['disjoint_unordered']:
        for k,v in zip(KINDS,(row[1]-row[10],row[1],sum(row[1:4]))):
            low,freq=d['groups'][k]
            need(0<=v-low<len(freq) and freq[v-low]>0,'missing complete day')
    return info
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source',type=Path)
    a=parser.parse_args();f=root/'window_counts.json';base=read(root/'production_days.json')
    if a.source:
        data=derive(Log(read(a.source)),base);verify(data,base)
        if not f.exists():save(f,data,False)
        need(encode(read(f))==encode(data),'mismatch')
    print(json.dumps(verify(read(f),base),allow_nan=False))

