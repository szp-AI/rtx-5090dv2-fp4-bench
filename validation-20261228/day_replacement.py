"""Counterfactual single-block replacement in fixed 24 h PRL windows.
Only retrospective aggregate arithmetic. Never connects to a miner or pool.
"""
from pathlib import Path
import sys,math,bisect,json,itertools
from collections import deque,Counter
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from stream_protocol import sha,need,read,encode
import prl_review as pr, fixed_time as ft
T=86400
U=2097152*2**32
H=10**12
TARGET=-(-400*T*H//U)
CAPS=[400,401,450,500]
WIDTHS=[600,1800,3600,7200,21600,43200,64800,86400]
NAMES=['fixed','recovery','version','last']
F=HERE/'day_replacement.json'
def ceil(a,b):return -(-a//b)
def shortest(gain,goal):
    """Shortest interval with signed sum >= goal. Empty interval allowed."""
    if goal<=0:return 0
    best=len(gain)+1;queue=deque([(0,0)])
    x=0
    for j,v in enumerate(gain,1):
        x+=v
        while queue and x-queue[0][1]>=goal:
            i,_=queue.popleft()
            best=min(best,j-i)
        while queue and queue[-1][1]>=x:queue.pop()
        queue.append((j,x))
    return best if best<=len(gain) else None
def maximum(gain,bound):
    """Maximum sum when allowed at most bound seconds, including no change."""
    q=deque([(0,0)]);x=best=0
    if not bound:return best
    for j,v in enumerate(gain,1):
        x+=v
        while q and q[0][0]<j-bound:q.popleft()
        best=max(best,x-q[0][1])
        while q and q[-1][1]>=x:q.pop()
        q.append((j,x))
    return best
def bracket(gain,goal,unit):
    width=shortest(gain,goal)
    if width==0:return [0,None,0]
    before=maximum(gain,len(gain)if width is None else width-1)//unit
    at=None
    if width is not None:
        at=maximum(gain,width)//unit
        need(at*unit>=goal,'upper witness')
    need(before*unit<goal,'shorter interval')
    return [width,before,at]
def lower(values):
    pref=list(itertools.accumulate(values,initial=0))
    return [min(v-pref[i]for i,v in enumerate(pref[b:]))for b in WIDTHS]
def bins(log,left):
    right=left+T
    need(log.left<=left<right<=log.right,'full log')
    credits=[0]*T
    for p in log.supported:
        for out in p['outcomes']:
            t=out[0]-left
            if 0<t<=T:credits[t-1]+=1
    # Paired in the same process only. If either endpoint is unavailable
    # give those seconds the full requested display for sensitivity.
    rate=[4000]*T;measured=0;low=0;high=0;lhs=0;rhs=0
    for p in log.parts:
        for a,b in zip(p['reports'],p['reports'][1:]):
            lo,hi=max(a[0],left)-left,min(b[0],right)-left
            if lo>=hi or a[1] is None or b[1]is None:continue
            n=hi-lo;slow,fast=sorted((a[1],b[1]))
            rate[lo:hi]=[fast+1]*n
            measured+=n;low+=slow*n;high+=fast*n
            lhs+=a[1]*n;rhs+=b[1]*n
    snap=log.interval(left,right)
    summary={k:snap[k]for k in ('versions','confirmed','accepted','stale','invalid','session_gap_s',
                    'unpaired_s','meter_seconds','area_tenths')}
    need(sum(credits)==snap['confirmed'] and measured<=snap['meter_seconds'],'coverage')
    need(sum(rate)==high+measured+(T-measured)*4000 and low+high==lhs+rhs,'display totals')
    summary['both']=[measured,lhs,rhs,low,high]
    return credits,rate,summary
def row(log,left):
    credits,rate,r=bins(log,left)
    a=max(0,TARGET-sum(credits));b=max(0,4000*T-sum(rate))
    need(len(credits)==len(rate)==T and min(rate)>=0,'rate length')
    r['counts']=lower(credits);r['display']=lower(rate)
    r['caps']=[]
    for c in CAPS:
        gain=[c*H-U*n for n in credits]
        alt=[10*c-v for v in rate]
        r['caps'].append([bracket(gain,a*U,U),bracket(alt,b,1)])
    return r
def summary(source):
    rows=[]
    for name in NAMES[:len(source)]:
        v=source[name]
        a=max(0,TARGET-v['confirmed'])
        coverage,l,r,low,high=v['both']
        full=high+coverage+(T-coverage)*4000
        b=max(0,4000*T-full)
        fixed=[]
        for width,n,cost in zip(WIDTHS,v['counts'],v['display'],strict=True):
            # Required TH/s in thousandths, rounded upward so the share test
            # respects the integer target. The display test is continuous.
            fixed.append([width,n,cost,ceil((a+n)*U,width*10**9),ceil((b+cost)*100,width)])
        scenarios=[]
        for c,(actual,shown) in zip(CAPS,v['caps'],strict=True):
            scenarios.append([c,ceil(a*U,c*H),*actual,*shown])
        rows.append(dict(id=name,missing=a,high=full,high_gap=b,replace=fixed,times=scenarios))
    return rows
def generate(records,snap=None):
    f=Path(records)
    base=read(f/('histextra.json.gz' if (f/'histextra.json.gz').is_file() else 'mining.json.gz'))
    plan=ft.verify(base,True);ft.require_plan(plan,plan['epoch'],*ft.OFFSETS)
    items=dict(fixed=row(pr.Log(base),ft.PRIMARY))
    if snap:
        z=Path(snap)
        # No timestamps leave this function. The recovery start is bound to
        # the local follow-up meter. The other two starts are in its later plan.
        starts=read(z/'plan.json');end=read(z/'endpoint.json')['utc']
        need(sha((z/'plan.json').read_bytes())=='a99adf8b19ff71c21eaccf5d884811c61c65e0963dfa1c241ba728f1e0a94f72','plan')
        clock=read(f/'follow/meter/method.json')['utc_origin_ns']
        begin=ceil(clock,10**9)+5
        ts=plan['epoch'];ref=max(ts+p['first']for p in base['parts'] if ts+p['first']<=begin-T)
        raw=read(z/'mining.json.gz')
        marks=[p for p in raw['parts']if not p['jobs']]
        for p in marks:
            need(p==dict(first=p['first'],last=p['first'],version=None,jobs=[],reports=[],outcomes=[]),'empty entry')
        current=pr.Log(dict(raw,parts=[p for p in raw['parts']if p['jobs']]))
        need(end<=ref+current.right<=end+96,'cumulative horizon')
        series=[[begin,begin+T]]+starts['windows']
        need(series==sorted(series) and all(b-a==T for a,b in series),'fixed dates')
        for name,(a,b)in zip(NAMES[1:],series,strict=True):
            if end>=b:items[name]=row(current,a-ref)
    data=dict(format='prl-replace-1',unit=U,goal=TARGET,widths=WIDTHS,caps=CAPS,rows=items,
              results=summary(items),settlement=None,live_changes=0)
    verify(data)
    return data

def verify(data):
    need(data['unit']==U and type(data['unit']) is int and data['format']=='prl-replace-1' and
         data['goal']==TARGET==3837 and data['widths']==WIDTHS and data['caps']==CAPS and
         data['settlement']is None and data['live_changes']==0,'definitions')
    rows=data['rows'];need(0<len(rows)<=4 and set(rows)==set(NAMES[:len(rows)]),'published rows')
    need(data['results']==summary(rows),'derived records')
    need(rows['fixed']['confirmed']==2633 and rows['fixed']['accepted']==2634,'fixed reference')
    for result in data['results']:
        r=rows[result['id']]
        need(0<=r['confirmed']<=r['accepted'] and r['session_gap_s']+r['unpaired_s']+r['meter_seconds']==T,'credit scope')
        seen,left,right,small,large=r['both']
        need(0<seen<=r['meter_seconds'] and 0<=small<=min(left,right)<=max(left,right)<=large and
             small+large==left+right and right<=r['area_tenths'],'pair bounds')
        need(r['counts']==sorted(r['counts']) and r['counts'][-1]==r['confirmed'] and
             r['display']==sorted(r['display']) and r['display'][-1]==result['high'],'width monotonicity')
        a=result['missing'];b=result['high_gap']
        for t in result['times']:
            c,minimal=t[:2]
            for i,need_gain in ((2,a),(5,b)):
                w,low,high=t[i:i+3]
                if not need_gain:
                    need([w,low,high]==[0,None,0],'no shortfall')
                    continue
                need(0<=low<need_gain,'lower bracket')
                if w is None:need(high is None,'no solution')
                else:
                    need((minimal if i==2 else 1)<=w<=T and high>=need_gain,'shortest bracket')
                    if i==2:need(high-low<=ceil(H*c,U),'receipt jump')
                    else:need(high-low<=10*c,'display jump')
                for length,n,v,x,y in result['replace']:
                    gain=length*c*H//U-n if i==2 else 10*c*length-v
                    if w is None or length<w:need(gain<=low,'all shorter widths')
                    if length==w:need(gain==high,'exact width')
                    if length==T and w is None:need(gain<need_gain,'unattainable witness')
        for j in (2,5):
            w=[t[j]if t[j]is not None else T+1 for t in result['times']]
            need(w==sorted(w,reverse=True),'increasing ceiling')
    return data
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--records',type=Path);p.add_argument('--snapshot',type=Path)
    p.add_argument('--export',type=Path)
    args=p.parse_args()
    if args.records:
        x=generate(args.records,args.snapshot)
        if args.export:
            with args.export.open('xb')as f:f.write(encode(x)+b'\n')
        else:need(x==read(F),'raw replay')
    else:
        need(args.export is None and args.snapshot is None,'records required')
        x=verify(read(F))
    print('Fixed 24-hour windows:',[(z['id'],z['missing'])for z in x['results']])
