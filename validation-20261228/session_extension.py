"""An extension of the last active process, not another prespecified day.
Only frequency tables and non-identifying aggregate counts are published.
"""
import argparse,json,sys
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import sha,encode,need,read,number,save
from window_counts import histogram,stats,KINDS
import prl_review as pr
FIELDS=('seconds','accepted','confirmed','stale','invalid')
def derive(old,tail):
    origin=pr.Log(old)
    before=old['parts'][-1]
    need(before['first']==tail['first'] and before['version']==tail['version']=='2.23.0','scope')
    full=dict(schema=old['schema'],unit=pr.WORK,parts=old['parts'][:-1]+[tail])
    joined=pr.Log(full)
    a=origin.right;b=joined.right
    need(0<b-a<pr.DAY,'new exposure')
    for col in ('jobs','outcomes','reports'):
        need(tail[col][:len(before[col])]==before[col],'session prefix')
    old_distributions=read(root/'window_counts.json')
    def group(key):
        t=[r[0] for p in joined.supported for r in p['outcomes']] if key=='confirmed' else [
            r[0] for r in joined.events if r[1]=='ok' or (key=='all_replies' and r[1] in ('stale','invalid'))]
        need(histogram(t,origin.left,a,pr.DAY)==old_distributions['groups'][key],'earlier frequency')
        return histogram(t,a+1-pr.DAY,b,pr.DAY)
    def span(left,right):
        q=joined.interval(left,right)
        return [q[k] for k in FIELDS]
    return dict(schema='rolling-extension-1',prior=sha(encode(old_distributions)),earlier=span(a-pr.DAY,a),
        recent=span(b-pr.DAY,b),added=span(a,b),dropped=span(a-pr.DAY,b-pr.DAY),
        groups={k:group(k) for k in KINDS},columns=list(FIELDS),settlement=None,energy=None)
def union(x,y):
    a,b=x;m,n=y
    lo=min(a,m);hi=max(a+len(b),m+len(n))
    need(0<=lo<=hi<=100000,'histogram span')
    out=[0]*(hi-lo)
    for start,v in (x,y):
        for i,total in enumerate(v):out[i+start-lo]+=total
    return [lo,out]
def verify(doc):
    prior=read(root/'window_counts.json')
    need(doc['schema']=='rolling-extension-1' and doc['prior']==sha(encode(prior))
         and set(doc['groups'])==set(KINDS) and doc['columns']==list(FIELDS)
         and doc['settlement'] is None and doc['energy'] is None,'identity')
    for k in ('earlier','recent','added','dropped'):
        v=doc[k]
        need(len(v)==len(FIELDS) and all(number(n) for n in v) and v[1]>=v[2],'reply groups')
    a,b,x,y=map(doc.get,('earlier','recent','added','dropped'))
    need(a[0]==b[0]==pr.DAY and 0<x[0]==y[0]<pr.DAY and all(
        prev+add==latest+drop for prev,latest,add,drop in zip(a,b,x,y)),'elapsed shift')
    result={}
    previous=None
    for key,v in zip(KINDS,[b[2],b[1],b[1]+b[3]+b[4]]):
        row=doc['groups'][key];lo,counts=row
        full=union(prior['groups'][key],row)
        need(sum(counts)==x[0] and lo<=v<lo+len(counts) and counts[v-lo]>0,'last window')
        if previous:
            i,j=previous
            def cumulative(start,items,q):
                return sum(items[:max(0,q-start+1)])
            need(all(cumulative(i,j,q)>=cumulative(lo,counts,q)
                     for q in range(min(i,lo),max(i+len(j),lo+len(counts)))),'credit order')
        previous=row
        result[key]=dict(extra=stats(row),total=stats(full))
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',nargs=2,type=Path)
    a=p.parse_args();target=root/'session_extension.json'
    if a.source:
        prior,close=map(read,a.source)
        need(close['original']==sha(encode(prior)),'original identity')
        result=derive(prior,close['tail']);verify(result)
        if not target.exists():save(target,result,False)
        need(result==read(target),'published distribution')
    print(json.dumps(verify(read(target)),indent=2))

