"""Bound every maximum-cardinality match in each of 16 hardware strata designs."""
from pathlib import Path
from itertools import combinations
from collections import defaultdict
import sys,math,json
from functools import lru_cache
sys.path.insert(0,str(Path(__file__).resolve().parent))
from extract109 import need,enc,sha,R90,HERE
DATA='fb5cb462cc028f68857f8f8e96e0bc431789c4aafd23ebe7175644f5d5876404'
S=10**6
UNIT=2**53
def integer(n):return type(n) is int and 0<=n<2**53
def bracket(num,den):
    need(den>0,'division')
    return [num//den,-(-num//den)]
def fields(o,text):need(type(o) is dict and set(o)==set(text.split()),'fields')
def expand(hist):
    need(type(hist) is list and hist,'data')
    prev=None;out=[]
    for row in hist:
        need(type(row) is list and len(row)==6 and all(map(integer,row)),'type')
        key=row[:5]
        need(0<row[4]<10000 and 0<row[5]<=1000 and (prev is None or prev<key),'order')
        out.extend([key]*row[5]);prev=key
    return out
def bounds(a,b,mask):
    need(integer(mask) and mask<16,'mask')
    def bins(rows):
        out=defaultdict(list)
        for row in rows:out[tuple(row[j] for j in range(4) if mask&(1<<j))].append(row[4])
        return out
    x,y=map(bins,(a,b))
    total=aa=ab=ba=bb=0;common=set(x)&set(y)
    for key in common:
        u=sorted(x[key]);v=sorted(y[key])
        k=min(len(u),len(v));total+=k
        aa+=sum(u[:k]);ab+=sum(u[-k:]);ba+=sum(v[:k]);bb+=sum(v[-k:])
    need(0<total<=min(len(a),len(b)) and aa<=ab and ba<=bb,'overlap')
    return dict(mask=mask,groups=len(common),pairs=total,unpaired=[len(a)-total,len(b)-total],
        old_dTH_sum=[aa,ab],new_dTH_sum=[ba,bb],delta_dTH_sum=[ba-ab,bb-aa],
        delta_micro_THS=[(ba-ab)*100000//total,-((aa-bb)*100000//total)])
def threshold(n,k,a,b):
    # Positive iff the upper binomial tail at p=a/(a+b) exceeds 1/40.
    need(0<k<=n and a>=0 and b>=0 and a+b>0,'counts')
    if a==0:return False
    z=math.gcd(a,b);a//=z;b//=z
    term=a**n;acc=term;target=(a+b)**n
    for j in range(n,k,-1):
        if 40*acc>=target:return True
        term=term*(j*b)//((n-j+1)*a)
        acc+=term
    return 40*acc>=target
@lru_cache(None)
def exact(old,new):
    need(integer(old) and integer(new) and 0<min(old,new) and old+new<=6000,'Poisson comparison')
    n=old+new
    den=2**n
    top=min(den,2*sum(math.comb(n,j) for j in range(min(old,new)+1)))
    def lower(m):return threshold(n,new,m,S)
    def upper(m):return not threshold(n,old,S,m)
    def cut(fn):
        l,h=0,4*S
        need(not fn(l) and fn(h),'domain')
        while h-l>1:
            mid=(l+h)//2
            if fn(mid):h=mid
            else:l=mid
        return [l,h]
    a,b=cut(lower),cut(upper)
    return dict(ratio_ppm=bracket(new*S,old),conditional_ratio95_ppm=[a[0],b[1]],two_sided_ppb=bracket(top*10**9,den))
def compute(obj):
    fields(obj,'baseline versions memory_MHz fan_percent keys observed_only pool_reconciled arms')
    need(obj['baseline']==R90 and obj['versions']==['v2.23.0','v2.24.0'] and
        obj['keys']==['core_MHz','reported_W','mV','temperature_C'] and obj['memory_MHz']==13801 and
        obj['fan_percent']==57 and obj['observed_only'] is True and obj['pool_reconciled'] is False,'scope')
    result=[]
    for r,t in zip(obj['arms'],(37515,37559),strict=True):
        fields(r,'seconds events histograms')
        need(type(r['seconds']) is int and r['seconds']==t and len(r['events'])==2,'time')
        a,b=map(expand,r['histograms'])
        need([len(a),len(b)]==[626,625+(t==37559)],'readings')
        for i in range(4):
            labels={q[i] for q in a+b}
            need(labels==set(range(len(labels))),'shared ranks')
        levels=[bounds(a,b,k) for k in range(16)]
        for x in levels:
            for y in levels:
                if y['mask']&x['mask']==x['mask']:need(x['pairs']>=y['pairs'],'nested match counts')
        stats=[]
        for label,rows,events in zip(obj['versions'],(a,b),r['events'],strict=True):
            need(len(events)==4 and all(integer(z) and z<=3000 for z in events),'event counts')
            speeds=[q[-1] for q in rows]
            stats.append(dict(version=label,headers=len(rows),min_max_dTH=[min(speeds),max(speeds)],
                 mean_micro_THS=bracket(sum(speeds)*100000,len(rows)),at_goal=sum(v>=4000 for v in speeds),
                 accepted=events[0],stale=events[1],invalid=events[2],errors=events[3],
                 receipt_micro_THS=bracket(events[0]*UNIT,t*10**6)))
        x,y=[q[0] for q in r['events']]
        result.append(dict(duration_s=t,needed=bracket(400*10**12*t,UNIT)[1],display=stats,
           observed_delta=y-x,inference=exact(x,y),matches=levels))
    return dict(source=sha(enc(obj)+b'\n'),estimates=result,decision_24h=None,causal_claim=False)
def verify(write=False):
    data=(HERE/'counts109.json').read_bytes()
    need(sha(data)==DATA,'counts')
    got=compute(json.loads(data));need(got['source']==DATA,'canonical')
    out=HERE/'summary109.json'
    if write:
        with out.open('xb') as w:w.write(enc(got)+b'\n')
    need(out.read_bytes()==enc(got)+b'\n','computed result')
    return got
if __name__=='__main__':
    need(sys.argv[1:] in [[],['--write']],'mode')
    for v in verify(bool(sys.argv[1:]))['estimates']:
        print('Seconds and receipts needed',v['duration_s'],v['needed'],v['inference'])
        print('Selected endpoints of the grid',[(x['pairs'],x['delta_micro_THS']) for x in v['matches'][::15]])
