"""Longest complete integer-second interval meeting the PRL target in a fixed trace.
Use receipt-pair endpoints on one path and second prefixes in Node. No GPU or network.
"""
from pathlib import Path
import sys,json,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import read,need,number,encode,sha,save
from prl_review import DAY,WORK,TARGET,Log
from window_counts import KINDS,histogram
from prl_day import verify as verify_days
GOAL=400*10**12
WIDTHS=[60,300,600,900,1200,1800,2700,3600,7200,21600,DAY]
def limit(w):
    return (w*GOAL+WORK-1)//WORK
def longest(t,s):
    # t is the sorted list of offsets in the slice (0,s]. Include ties.
    # n receipts from i through j fit iff (t[j]-t[i]+1)*G <= (j+1-i)*W.
    # Every fitting span can be extended up to min(s, floor(n*W/G)).
    need(number(s) and s>0 and all(number(v) and 0<v<=s for v in t)
        and all(x<=y for x,y in zip(t,t[1:])),'timestamps')
    stack=[]
    for i,z in enumerate(t):
        a=i*WORK-(z-1)*GOAL
        if not stack or a<stack[-1][1]:stack.append((i,a))
    best=0
    for j in range(len(t)-1,-1,-1):
        b=(j+1)*WORK-t[j]*GOAL
        while stack and stack[-1][1]<=b:
            i,_=stack.pop()
            if i<=j:best=max(best,j-i+1)
    return min(s,best*WORK//GOAL)
def count(t,s,w):
    lo,v=histogram(t,0,s,w)
    return [w,limit(w),s-w+1,sum(v[max(0,limit(w)-lo):]),lo+len(v)-1]
def summary(t,s,widths=WIDTHS):
    d=longest(t,s)
    return dict(credits=len(t),seconds=s,longest=d,
        rows=[count(t,s,w) for w in sorted(set([*widths,d,d+1])) if 0<w<=s])
def derive(log,base):
    a=base['plan']['fixed'];left=log.left;right=log.right
    groups=[sorted(v[0] for part in log.supported for v in part['outcomes']),
            sorted(v[0] for v in log.events if v[1]=='ok'),
            sorted(v[0] for v in log.events if v[1] in ('ok','invalid','stale'))]
    out={}
    for scope,l,r in [('fixed',a,a+DAY),('history',left,right)]:
        out[scope]={k:summary([v-l for v in q if l<v<=r],r-l) for k,q in zip(KINDS,groups)}
    return dict(schema='longest-prl-target-interval/1',work=WORK,goal=GOAL,
                source=sha(encode(base)),columns='width_s required windows hits max_count'.split(),scopes=out)
def check(x,base,windows):
    fixed=verify_days(base)['fixed']
    need(x['schema']=='longest-prl-target-interval/1' and x['source']==sha(encode(base))==windows['day_digest']
         and x['work']==WORK and x['goal']==GOAL and set(x['scopes'])=={'fixed','history'}
         and x['columns']=='width_s required windows hits max_count'.split(),'source')
    result={}
    for name,tables in x['scopes'].items():
        s=DAY if name=='fixed' else windows['seconds']
        need(set(tables)==set(KINDS),'labels')
        result[name]={}
        prev={}
        for k in KINDS:
            q=tables[k];n=q['credits'];d=q['longest'];rows=q['rows']
            widths=sorted(w for w in set([*WIDTHS,d,d+1]) if 0<w<=s)
            need(q['seconds']==s and number(n) and number(d) and d<=s and
                 [r[0] for r in rows]==widths and (d>0)==(n>0),'extent')
            if prev:need(prev['n']<=n and prev['d']<=d,'longest order')
            by={}
            for w,target,total,hit,peak in rows:
                need(all(number(v) for v in [w,target,total,hit,peak]) and
                     target==limit(w) and total==s-w+1 and hit<=total and peak<=n and
                     (peak>=target)==(hit>0) and (w<=d or not hit) and
                     (w!=d or (hit and min(s,peak*WORK//GOAL)==d)),'window')
                if prev and w in prev['rows']:
                    below=prev['rows'][w]
                    need(below[0]<=hit and below[1]<=peak,'nested outcomes')
                by[w]=[hit,peak]
            if name=='history':
                base0,freq=windows['groups'][k]
                need(by[DAY]==[sum(freq[max(0,TARGET-base0):]),base0+len(freq)-1],'24 h identity')
            else:
                need(n==by[DAY][1] and (k!='confirmed' or n==fixed['confirmed']),'predefined day')
            result[name][k]=dict(seconds=d,credits=n,peak=by[d][1] if d else 0,
                ties=by[d][0] if d else 0,hits_900=by[900][0],hits_1800=by[1800][0],hits_3600=by[3600][0])
            prev=dict(n=n,d=d,rows=by)
    return result
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path);args=parser.parse_args()
    base=read(root/'production_days.json');windows=read(root/'window_counts.json')
    target=root/'prl_span.json'
    if args.source:
        d=derive(Log(read(args.source)),base);check(d,base,windows)
        if not target.exists():save(target,d,False)
        need(encode(read(target))==encode(d),'span summary')
    print(json.dumps(check(read(target),base,windows)))

