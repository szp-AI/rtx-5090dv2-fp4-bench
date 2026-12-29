"""All millisecond-aligned, half-open windows of signed completions."""
from pathlib import Path
from collections import Counter
import json,gzip,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from q0proof import dump,require,UNIT
from bounds import review,columns,ceil
MS=10**6
WIDTHS=[1000,5000,30000,60000,300000,900000,1800000]
def hist(s,t,w,first,extra):
    # For starts j, j+first <= timestamp < j+w+extra.
    end=t-w;events=Counter({0:0,end+1:0})
    for stamp in s:
        lo=max(0,stamp-w-extra+1);hi=min(end,stamp-first)
        if lo<=hi:
            events[lo]+=1;events[hi+1]-=1
    q=Counter();starts={};prev=cur=0
    for k,v in sorted(events.items()):
        if prev<k:
            q[cur]+=k-prev
            starts.setdefault(cur,prev)
        cur+=v;prev=k
    require(sum(q.values())==end+1 and cur==0 and min(q)>=0,'overlap count')
    return q,starts
def windows(s,T,w):
    t=T//MS
    require(0<w<=t and all(type(k) is int and 0<=k<=t for k in s) and sorted(s)==list(s),'clocks')
    q,at=hist(s,t,w,0,0)
    n=t-w+1
    def pct(h):
        cum=0
        for k,m in sorted(q.items()):
            cum+=m
            if cum*100>=h*n:return k
    lo=hist(s,t,w,1,0)[0]
    hi=hist(s,t,w,0,1)[0]
    require(min(lo)<=min(q)<=max(q)<=max(hi),'bounds')
    target=ceil(3352*w*10**9,UNIT)
    return dict(width_ms=w,starts=n,minimum=min(q),maximum=max(q),
        min_start_ms=at[min(q)],max_start_ms=at[max(q)],percentiles_5_50_95=[pct(h) for h in (5,50,95)],
        need=target,at_target=sum(v for k,v in q.items() if k>=target),
        conservative_any=[min(lo),max(hi)],count_hist=sorted([k,m] for k,m in q.items()))
def report(folder):
    x=review(folder)
    src=json.loads((folder/'ceilings.json').read_bytes())
    data=[]
    for z in src['chunks']:data.extend(json.loads(gzip.decompress((folder/z['name']).read_bytes())))
    _,_,s,ev=columns(data)
    dt=x['elapsed_ns']
    periods=[windows(s,dt,w) for w in WIDTHS if w*MS<=dt]
    return dict(complete=x['shots'],elapsed_ns=dt,signed_ms_offset_floor=True,
        maximum_adjacent_ms=max(b-a for a,b in zip(s,s[1:])),event_ns=sum(ev),
        upper_median_event_ns=sorted(ev)[len(ev)//2],rows=periods)
def test():
    from itertools import combinations_with_replacement
    checks=0
    for t in range(1,8):
        for w in range(1,t+1):
            for combo in combinations_with_replacement(range(t+1),3):
                v=windows(list(combo),t*MS+1234,w)
                exact=[sum(j<=z<j+w for z in combo) for j in range(t-w+1)]
                lo=[sum(j<z<j+w for z in combo) for j in range(t-w+1)]
                hi=[sum(j<=z<=j+w for z in combo) for j in range(t-w+1)]
                require(v['minimum']==min(exact) and v['maximum']==max(exact) and
                  v['min_start_ms']==exact.index(min(exact)) and v['max_start_ms']==exact.index(max(exact))
                  and v['conservative_any']==[min(lo),max(hi)] and dict(v['count_hist'])==dict(Counter(exact)),'fixture')
                checks+=1
    print('Completion windows',checks)
if __name__=='__main__':
    if sys.argv[1:]==['--test']:test()
    elif len(sys.argv)==3 and sys.argv[1]=='--write':
        folder=Path(sys.argv[2])
        encoded=dump(report(folder))+b'\n'
        with (folder/'steady.json').open('xb') as out:out.write(encoded)
    else:
        require(len(sys.argv)<=2,'one folder')
        folder=Path(sys.argv[1]) if len(sys.argv)>1 else HERE
        info=report(folder)
        require((folder/'steady.json').read_bytes()==dump(info)+b'\n','completion report')
        print('OK',len(info['rows']),sum(q['starts'] for q in info['rows']))
