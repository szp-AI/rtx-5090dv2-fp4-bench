"""Reconcile the full and shorter PRL records without changing the fixed day.

The default path checks a non-temporal public aggregate. A private projection,
if supplied, additionally regenerates all counts and every interval.
"""
from pathlib import Path
from hashlib import sha256
from collections import Counter
from bisect import bisect_right
import gzip, json, sys
HERE=Path(__file__).resolve().parent
DAY=86400
UNIT=1<<53
RATE=400*10**12
END=755666
LOCAL=383736
CHANGE=718151
RETURN=END-19*3600
FIXED=563865
FIRST_END=652761
OLD_END=672378
SNAPSHOT='15d0405e707cccbf8f7af4f9a3c702b4e6963fa8405b09d1f43303a57cc19bef'
PUBLIC='42ec1adf8d29554a284a54aa1c35e539af5d32894eb9882511a381ca0c217519'
PROFILES=('confirmed','accepted','all_replies')
WINDOWS={'earlier':(DAY,LOCAL+DAY-1),'common':(LOCAL+DAY,END),'old_version':(DAY,261836),
         'first':(DAY,FIRST_END),'extension':(FIRST_END+1,OLD_END),'after':(OLD_END+1,END)}
DURATIONS=(1800,2139,2140,3600,21600,43200,64800,DAY)
def need(c,m):
    if not c:raise ValueError(m)
def enc(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(s):return sha256(s).hexdigest()
def target(t):return (RATE*t+UNIT-1)//UNIT
def integers(*values):return all(type(x) is int and abs(x)<1<<53 for x in values)
def validate(data):
    need(set(data)=={'schema','parts'} and data['schema']=='R90-local','schema')
    p=data['parts']
    need(len(p)==55 and [s['v'] for s in p]==['v2.22.7']*2+['v2.23.0']*52+['v2.24.0'],'version ledger')
    merged=[]
    for i,s in enumerate(p):
        need(set(s)=={'v','a','z','jobs','events','reports'} and integers(s['a'],s['z'],s['jobs']) and
             -60<=s['a']<s['z']<=END+70 and s['jobs']>0,'session')
        if i:
            need(p[i-1]['z']==s['a']==CHANGE if i==54 else p[i-1]['z']<s['a'],'session order')
        e=s['events']; rs=s['reports']; prev=s['a']; counts=[(0,0)]
        for t,k in e:
            need(integers(t,k) and prev<=t<=s['z'] and 0<=k<=3 and t!=CHANGE,'event')
            first,second=counts[-1]
            counts.append((first+(k==0),second+(k==2)))
            prev=t
        prev=s['a'];last=0
        need(rs,'empty process')
        for j,(t,h,n,a,b,r) in enumerate(rs):
            need(integers(t,h,n,a,b) and prev<t<=s['z'] and (j==0 or t-prev<=70) and t!=CHANGE and
                 (r is None or integers(r) and 0<=r<=100000),'report')
            if h!=n:merged.append((i,t,h,n))
            need(last<=h<=n<=len(e) and (h==n or e[h:n]==[[t,0]]) and (n==0 or e[n-1][0]<=t) and (n==len(e) or e[n][0]>=t)
                 and (a,b)==counts[n],'joint prefix')
            prev=t;last=n
    need(merged==[(1,261716,534,535)],'card interleaving')
    need((p[0]['reports'][0][0],p[1]['reports'][-1][0],p[39]['reports'][0][0],p[51]['reports'][-1][0],
          p[53]['a'])==(0,261836,LOCAL,OLD_END,RETURN+198),'scope')
    need(p[54]['reports'][-2][0]<=END<p[54]['reports'][-1][0],'tail coverage')
    need(sum(len(s['reports']) for s in p)==12073,'report count')
    return p
def sources(p):
    raw=[];confirmed=[];all_replies=[]
    for s in p:
        accepts=[t for t,k in s['events'] if k==0]
        confirmed.extend(accepts[:s['reports'][-1][3]])
        raw.extend(accepts)
        all_replies.extend(t for t,k in s['events'] if k in (0,1,2))
    return dict(confirmed=confirmed,accepted=raw,all_replies=all_replies)
def interval(p,s,a,b):
    def cnt(x):return bisect_right(x,b)-bisect_right(x,a)
    meter=area=gap=0
    for part in p:
        for left,right in zip(part['reports'],part['reports'][1:]):
            if right[5] is None:continue
            n=max(0,min(b,right[0])-max(a,left[0]))
            meter+=n;area+=n*right[5]
    for l,r in zip(p,p[1:]):gap+=max(0,min(b,r['a'])-max(a,l['z']))
    e=Counter(k for part in p for t,k in part['events'] if a<t<=b)
    need(cnt(s['accepted'])==e[0] and cnt(s['all_replies'])==e[0]+e[1]+e[2],'event accounting')
    return [b-a,e[0],cnt(s['confirmed']),e[1],e[2],gap,b-a-gap-meter,meter,area]
def histogram(v,lo,hi,width):
    # Each receipt contributes +1 to integer endpoints t <= end < t+width.
    start=bisect_right(v,lo-width)
    delta=Counter()
    for t in v[start:bisect_right(v,hi)]:
        delta[max(lo,t)]+=1;delta[min(hi+1,t+width)]-=1
    h=Counter();n=0;prev=lo
    for j in sorted(set(delta)|{hi+1}):
        if j>prev:h[n]+=j-prev
        n+=delta[j];prev=j
    need(n==0 and sum(h.values())==hi-lo+1,'window closure')
    return h
def pack(h):
    a,b=min(h),max(h)
    return [a,[h[x] for x in range(a,b+1)]]
def unpack(r,span):
    a,v=r
    need(integers(a) and a>=0 and 0<len(v)<=10000 and v[0] and v[-1] and
         integers(*v) and all(n>=0 for n in v) and sum(v)==span,'histogram')
    return Counter({a+i:n for i,n in enumerate(v) if n})
def longest(v,a,b):
    # For integer endpoints, a nonnegative change of this prefix is exactly
    # the target test. Retain decreasing record lows and scan from the right.
    need(0<=a<b,'duration')
    h=Counter(t-a for t in v if a<t<=b)
    low=[];gain=0
    for i in range(b-a+1):
        if i:gain+=h[i]*UNIT-RATE
        if not low or low[-1][1]>gain:low.append((i,gain))
    best=0
    for i in range(b-a,-1,-1):
        while low and gain>=low[-1][1]:
            best=max(best,i-low.pop()[0])
        if i:gain-=h[i]*UNIT-RATE
    need(not low and gain==0,'prefix balance')
    return best
def spans(v,a,b):
    rows=[]
    for d in DURATIONS:
        if d>b-a:continue
        h=histogram(v,a+d,b,d)
        rows.append([d,target(d),sum(h.values()),sum(n for k,n in h.items() if k>=target(d)),max(h)])
    return dict(seconds=b-a,credits=bisect_right(v,b)-bisect_right(v,a),longest=longest(v,a,b),rows=rows)
def generate(data):
    p=validate(data)
    need(digest(enc(data))==SNAPSHOT,'private projection')
    s=sources(p)
    q={k:{key:pack(histogram(v,lo,hi,DAY)) for key,v in s.items()} for k,(lo,hi) in WINDOWS.items()}
    slices=dict(added=(OLD_END,END),removed=(OLD_END-DAY,END-DAY),prior_day=(OLD_END-DAY,OLD_END),last=(END-DAY,END),
                observation=(RETURN,END),fixed=(FIXED,FIXED+DAY),from_launch=(RETURN+198,END))
    return dict(schema='R90-aggregate',hist=q,intervals={k:interval(p,s,*ab) for k,ab in slices.items()},
                spans={k:spans(s['confirmed'],t,END) for k,t in [('whole',0),('observation',RETURN)]},
                independent_settlement=None,full_history_watts=None)
# Read-only comparison with commit 986f4790435f487badbe958094e30fe8e13807d5.
REFS={
 'first':('window_counts','adfd47b64d3cb7e2e80493887039929f4f9087dd02c158f86360337d2245a771'),
 'extension':('session_extension','e650b1361268f09875e160380c45d48eb5472da899b944fbf758fbd718b6c919'),
 'after':('rolling_after','f13788628416cfb3b02e67a327e2055f1643875c33cd2d58621dddce05d12605')}
def compare(d,folder):
    count=0
    for k,(name,h) in REFS.items():
        raw=(folder/(name+'.json')).read_bytes()
        need(digest(raw)==h,'reference digest')
        v=json.loads(raw)
        need(enc(v['groups'])==enc(d['hist'][k]),'histogram comparison')
        count+=sum(len(r[1]) for r in v['groups'].values())
        if k=='after':
            need(enc(v['spans'])==enc(d['spans']),'duration comparison')
            for key in ('prior_day','last','observation','added','removed'):
                need(enc(v[key])==enc(d['intervals'][key]),'interval comparison')
    need(count==3173,'bins')
def check(d):
    need(set(d)=={'schema','hist','intervals','spans','independent_settlement','full_history_watts'} and
         d['schema']=='R90-aggregate' and d['full_history_watts'] is None and d['independent_settlement'] is None,'claim')
    need(set(d['hist'])==set(WINDOWS),'periods')
    hs={}
    for k,(a,b) in WINDOWS.items():
        need(set(d['hist'][k])==set(PROFILES),'classes')
        h=[unpack(d['hist'][k][key],b-a+1) for key in PROFILES]
        for th in set().union(*(set(f) for f in h)):
            c=[sum(n for v,n in f.items() if v>=th) for f in h]
            need(c[0]<=c[1]<=c[2],'threshold ordering')
        hs[k]=h
    for j in range(3):
        need(hs['first'][j]+hs['extension'][j]+hs['after'][j]==hs['earlier'][j]+hs['common'][j],'partition')
        need(not (hs['old_version'][j]-hs['earlier'][j]),'old version subset')
    e,c,o=[hs[k][0] for k in ('earlier','common','old_version')]
    need(max(o)==max(e)==2760 and e[2760]==o[2760]==38 and max(c)==2717 and c[2717]==41,'peaks')
    need(max(hs['common'][2]+hs['earlier'][2])==2766<target(DAY)==3837,'generous scenario')
    u=d['intervals']
    need(set(u)=={'added','removed','prior_day','last','observation','fixed','from_launch'},'interval sets')
    for v in u.values():
        need(len(v)==9 and integers(*v) and min(v)>=0 and v[1]>=v[2] and v[5]+v[6]+v[7]==v[0],'coverage')
    need([a+b-c for a,b,c in zip(u['prior_day'],u['added'],u['removed'])]==u['last'],'interval shift')
    need([x-y for x,y in zip(u['observation'],u['from_launch'])]==[198,0,0,0,0,198,0,0,0],'observation clock')
    need(u['fixed'][:5]==[DAY,2634,2633,9,0] and u['last'][2]==2212 and u['observation'][2]==2110,'fixed days')
    need(set(d['spans'])=={'whole','observation'},'scopes')
    for name,n,v in [('whole',END,22265),('observation',19*3600,2110)]:
        r=d['spans'][name]
        need(set(r)=={'seconds','credits','rows','longest'} and (r['seconds'],r['longest'],r['credits'])==(n,2139,v),'span')
        need([row[0] for row in r['rows']]==[k for k in DURATIONS if k<=n],'width')
        for width,due,total,hit,peak in r['rows']:
            need(integers(width,due,total,hit,peak) and total==n-width+1 and due==target(width) and
                 0<=hit<=total and (peak>=due)==(hit>0) and 0<=peak<=v,'span count')
            if width>=2139:need((width==2139)==(hit>0),'longest boundary')
            if width==DAY:need(total==sum(e.values())+sum(c.values()) and peak==max(e+c),'daily')
    need(digest(enc(d)+b'\n')==PUBLIC,'frozen aggregate')
    return [[name,sum(q.values()),max(q),max(q)*UNIT/(10**12*DAY)] for name,q in
            [('old_version',o),('earlier',e),('common',c),('whole',e+c)]]
def main():
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--records',type=Path)
    ap.add_argument('--references',type=Path)
    opt=ap.parse_args()
    raw=(HERE/'aggregate90.json').read_bytes()
    need(digest(raw)==PUBLIC,'aggregate bytes')
    d=json.loads(raw)
    for row in check(d):print(*row)
    if opt.references:
        compare(d,opt.references)
        print('3 reference files, 9 histograms, 3173 bins, 5 intervals and 2 duration sweeps agree.')
    if opt.records:
        data=gzip.decompress(opt.records.read_bytes())
        need(digest(data)==SNAPSHOT and enc(generate(json.loads(data)))+b'\n'==raw,'private replay')
        print('55 sessions and 12073 counter observations regenerated all aggregates.')
    print('No independent settlement or continuous power claim.')
if __name__=='__main__':main()
