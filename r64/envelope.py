"""Anonymous envelope of rolling 24-hour PRL counts. No individual times leave the local parser."""
from pathlib import Path
from bisect import bisect_right
from collections import Counter
import json,sys
root=Path(__file__).resolve().parent
DAY=86400
UNIT=2**53
THRESHOLD=400*10**12
def need(ok,msg):
    if not ok:raise ValueError(msg)
def from_local(folder):
    def read(name):return json.loads((folder/(name+'.json')).read_bytes())
    series=read('series')
    audit=read('audit')
    control=read('receipt_support')
    counted=[];uncovered=[]
    left=series[0]['reports'][0][0];right=series[-1]['reports'][-1][0]
    for s in series:
        hits=[t for t,k in s['events'] if k=='accepted']
        latest=s['reports'][-1];n=latest[2]
        need(0<=n<=len(hits) and all(t<=latest[0] for t in hits[:n]),'support')
        need(all(t>=latest[0] for t in hits[n:]),'tail order')
        counted.extend(hits[:n]);uncovered.extend(t for t in hits[n:] if t<=right)
    need(counted==sorted(counted) and uncovered==sorted(uncovered),'order')
    def obs(t):
        def count(a):return bisect_right(a,t)-bisect_right(a,t-DAY)
        return [count(counted),count(uncovered)]
    hist=Counter(tuple(obs(t)) for t in range(left+DAY,right+1))
    known={'primary':series[11]['reports'][0][0]+DAY,'latest':right}
    pairs={k:obs(t) for k,t in known.items()}
    for k,name in [('primary','report_11'),('latest','latest')]:
        c=control['days'][name]
        need(pairs[k]==[c['supported'],c['tail']] and sum(pairs[k])==c['accepted'],'reference')
    d=dict(span_seconds=right-left,window_seconds=DAY,unit=str(UNIT),settled=False,
           pairs=pairs,histogram=[[a,b,n] for (a,b),n in sorted(hist.items())])
    v=review(d)
    need(v['windows']==audit['total_windows'] and v['count_met']==audit['pass_windows'],'scan')
    need(v['peak']==audit['max24']['accepted']==control['max_accepted'] and
         v['peak_supported']==control['max_supported'] and v['max_tail']==control['max_uncovered'],'peak')
    return d
def review(v):
    need(set(v)==set('span_seconds window_seconds unit settled pairs histogram'.split()),'scope')
    need(type(v['window_seconds']) is int and v['window_seconds']==DAY and
         type(v['span_seconds']) is int and DAY<=v['span_seconds']<10**8,'span')
    need(v['unit']==str(UNIT) and v['settled'] is False,'unit')
    rows=v['histogram'];seen=set()
    need(type(rows) is list and 0<len(rows)<=v['span_seconds']-DAY+1,'histogram')
    required=(DAY*THRESHOLD+UNIT-1)//UNIT
    tot=raw=backed=0
    for r in rows:
        need(type(r) is list and len(r)==3 and all(type(x) is int and 0<=x<10**8 for x in r),'row')
        a,b,n=r
        need(n>0 and (a,b) not in seen,'multiplicity')
        seen.add((a,b));tot+=n
        if a+b>=required:raw+=n
        if a>=required:backed+=n
    need(rows==sorted(rows) and tot==v['span_seconds']-DAY+1,'endpoints')
    pairs=v['pairs']
    need(set(pairs)=={'primary','latest'} and all(type(x) is list and
         all(type(n) is int for n in x) and tuple(x) in seen for x in pairs.values()),'fixed')
    vals=[a+b for a,b,n in rows];high=max(vals)
    return dict(windows=tot,peak=high,peak_supported=max(a for a,_,_ in rows),
          min_supported=rows[0][0],max_tail=max(t for _,t,_ in rows),
          peak_TH_s=UNIT*high/DAY/1e12,need_count=required,count_met=raw,supported_met=backed,
          shortfall=max(required-high,0),device_pass=None)
if __name__=='__main__':
    d=json.loads((root/'envelope.json').read_bytes())
    if sys.argv[1:]:
        need(len(sys.argv)==3 and sys.argv[1]=='--local' and from_local(Path(sys.argv[2]))==d,'local')
    need(sum(d['pairs']['primary'])==sum(r['accepted'] for r in json.loads((root/'day.json').read_bytes())['hours']),'day')
    need(d['pairs']['primary'][0]==sum(r['supported'] for r in json.loads((root/'day.json').read_bytes())['hours']),'support')
    print(json.dumps(review(d),sort_keys=True))
