"""Offline, aggregate checks of three controls for a local 2.23.0 -> 2.24.0 change."""
from pathlib import Path
from collections import defaultdict
from fractions import Fraction as Q
from bisect import bisect_right as right
import sys,json,gzip
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import prl_review as pr
from prl_review import require as need
H=3600
WINDOW=12*H
FIELDS='seconds confirmed accepted unconfirmed stale invalid errors closed session_gap_s unpaired_s meter_seconds area_tenths'.split()
MATCH=[(7,),(7,6),(7,6,8),(7,6,8,4),(7,6,8,4,5,9),(7,6,8,4,5,9,10)]
def clean(doc):
    kept=[];allp=doc['parts']
    for i,x in enumerate(allp):
        if x['jobs']:kept.append(x);continue
        t=x['first']
        need(0<i<len(allp)-1 and allp[i-1]['last']<=t<=allp[i+1]['first'] and
             x==dict(first=t,last=t,jobs=[],reports=[],outcomes=[],version=None),'empty marker with content')
    return dict(doc,parts=kept)
def frac(v):return [str(v.numerator),str(v.denominator)]
def prob(a,b):
    # Descriptive exact equal-intensity reference in billionths, round half up.
    n=a+b
    need(0<=n<=20000,'count range')
    choose=total=1
    for i in range(1,min(a,b)+1):
        choose=choose*(n+1-i)//i;total+=choose
    return min(10**9,(2*total*10**9*2+2**n)//(2**(n+1)))
def reference(log,p,left,duration):
    end=left+duration
    need(p['first']<=left<end<=p['last'],'single process')
    x=log.interval(left,end)
    need(x['sessions']==1 and x['session_gap_s']==0 and x['unconfirmed']==0,'supported interval')
    table=[tuple(a)+((a[0]-left-1)//H,) for a in p['reports'] if left<a[0]<=end and a[1] is not None]
    need(table and all(all(type(i) is int for i in a) and a[1]>0 for a in table),'metric type')
    y={k:x[k] for k in FIELDS}
    y['n']=len(table)
    y['memory']=sorted(set(r[7] for r in table))
    y['jobs']=right(p['jobs'],end)-right(p['jobs'],left)
    y['sums']=[sum((min(b[0],end)-max(a[0],left))*b[j] for a,b in zip(p['reports'],p['reports'][1:])
        if b[1] is not None and b[0]>left and a[0]<end) for j in (4,5,6,7,8,9)]
    return y,table
def groups(A,B,idx):
    def group(x):
        ans=defaultdict(list)
        for r in x:ans[tuple(r[j] for j in idx)].append(r[1])
        return ans
    g,h=group(A),group(B)
    common=set(g)&set(h)
    if not common:return None
    lo=hi=total=0;mid=Q(0)
    for k in common:
        a,b=sorted(g[k]),sorted(h[k])
        n=min(len(a),len(b));total+=n
        mid+=n*(Q(sum(b),len(b))-Q(sum(a),len(a)))
        lo+=sum(b[:n])-sum(a[-n:])
        hi+=sum(b[-n:])-sum(a[:n])
    need(lo<=mid<=hi,'sharp bounds')
    return dict(cells=len(common),used=total,min_tenths=lo,max_tenths=hi,mean=frac(mid/(10*total)))
def compare(log,a,b,sa,sb,w,match):
    before,A=reference(log,a,sa,w);after,B=reference(log,b,sb,w)
    return dict(before=before,after=after,tail_ppb=prob(before['confirmed'],after['confirmed']),
        strata=[groups(A,B,idx) for idx in MATCH] if match else None)
def block(p):
    run=None;values=[]
    for a,b in zip(p['reports'],p['reports'][1:]):
        if not b[1] or b[7]!=13801:run=None;values=[];continue
        if run is None:run=a[0]
        values.extend([b[1]]*(b[0]-a[0]))
        if len(values)>=WINDOW:return run,values[:WINDOW]
    raise ValueError('missing consecutive twelve hours')
def scan(p,left,rates):
    ok=[t for t,label,_,_ in p['outcomes'] if label=='ok'][:p['reports'][-1][2]]
    out=[]
    counts=[right(ok,t) for t in range(left,left+WINDOW+1)]
    for n in (8*H,11*H):
        units=sum(rates[:n]);lo=hi=units
        cmin=cmax=counts[n]-counts[0]
        for i in range(1,WINDOW-n+1):
            units+=rates[i+n-1]-rates[i-1];lo=min(lo,units);hi=max(hi,units)
            c=counts[i+n]-counts[i];cmin=min(c,cmin);cmax=max(c,cmax)
        out.append(dict(seconds=n,windows=WINDOW-n+1,area=[lo,hi],accepted=[cmin,cmax]))
    return out
def build(doc):
    log=pr.Log(clean(doc))
    old='2.23.0';new='2.24.0'
    switches=[(a,b) for a,b in zip(log.parts,log.parts[1:]) if a['version']==old and b['version']==new and a['last']==b['first']]
    need(len(switches)==1,'only one version change')
    prev,newer=switches[0];v=newer['first']
    older=[p for p in log.parts if p['version']==old and p['first']<=v-24*H<p['last']]
    need(len(older)==1,'one historical control')
    prior=older[0]
    need(v-13*H<=prior['last']<v-12*H,'11 hours before an interruption')
    results=[]
    for p,lag,n in [(prev,8,8),(prior,24,8),(prior,24,11)]:
        for skip in [0,1]:
            results.append(compare(log,p,newer,v-(lag-skip)*H,v+skip*H,(n-skip)*H,not skip))
    a,ar=block(prior);b,br=block(newer)
    same=compare(log,prior,newer,a,b,WINDOW,False)
    for key,rates in [('before',ar),('after',br)]:
        row=same[key]
        need(row['area_tenths']==sum(rates) and row['meter_seconds']==WINDOW,'continuous coverage')
    s=[scan(prior,a,ar),scan(newer,b,br)]
    return dict(format='matched-switch-1',work=str(pr.WORK),days_accepted=None,independent_pool=None,
        comparisons=results,continuous=same,moving=s)
def check(q):
    need(q['format']=='matched-switch-1' and q['work']==str(pr.WORK) and q['days_accepted'] is q['independent_pool'] is None,'scope')
    cm=q['comparisons'];need(len(cm)==6 and cm[0]['after']==cm[2]['after'] and cm[1]['after']==cm[3]['after'],'shared comparison')
    for i,x in enumerate(cm+[q['continuous']]):
        a,b=x['before'],x['after']
        need(a['seconds']==b['seconds']==H*[8,7,8,7,11,10,12][i],'horizon')
        need(x['tail_ppb']==prob(a['confirmed'],b['confirmed']),'tail')
        for k,z in enumerate([a,b]):
            need(z['memory']==([14001] if i<2 and k==0 else [13801]),'memory setting')
            need(z['accepted']==z['confirmed'] and z['unconfirmed']==z['session_gap_s']==0,'coverage')
            need(z['meter_seconds']+z['unpaired_s']==z['seconds'] and z['sums'][3]==z['memory'][0]*z['meter_seconds'],'display')
            need(0<z['confirmed']*pr.WORK<400*10**12*z['seconds'],'below target')
        if i in (0,2,4):
            need(len(x['strata'])==len(MATCH),'layers')
            n=min(a['n'],b['n'])
            for g in x['strata']:
                if g is None:need(i==0,'absent only in adjacent sample');continue
                need(i!=0 and 0<g['cells']<=g['used']<=n,'common support')
                n=g['used'];v=Q(*map(int,g['mean']))*10*n
                need(g['min_tenths']<=v<=g['max_tenths'],'ordered bounds')
        else:need(x['strata'] is None,'no additional matching')
    for pair in q['moving']:
        for n,r in zip((8*H,11*H),pair,strict=True):
            need(r['windows']==WINDOW-n+1 and r['seconds']==n,'sliding counts')
            for label in ['area','accepted']:need(0<r[label][0]<=r[label][1],'range')
    return q
def main():
    path=ROOT/'switch224.json'
    if len(sys.argv)>1:
        q=check(build(json.loads(gzip.decompress(Path(sys.argv[1]).read_bytes()))))
        if '--print-json' in sys.argv:print(json.dumps(q,sort_keys=True,separators=(',',':')));return
        need(q==json.loads(path.read_bytes()),'published aggregate')
    else:q=check(json.loads(path.read_bytes()))
    print('Verified controls and exact equal-count tails.',sum(v['windows'] for s in q['moving'] for v in s),'overlapping intervals.')
if __name__=='__main__':main()
