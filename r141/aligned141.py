"""Short aligned observations of PRL receipts, miner status and cumulative GPU energy. Integer arithmetic."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
from bisect import bisect_left,bisect_right
import gzip,json,sys
HERE=Path(__file__).resolve().parent
NS=10**9
WORK=2**53
TRG=400*10**12
def need(v,m):
    if not v:raise ValueError(m)
def integer(x):return type(x) is int and -(1<<53)<x<(1<<53)
def ints(row,n):
    need(type(row) is list and len(row)==n and all(map(integer,row)),'integer record')
def enc(d):return json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def sha(b):return sha256(b).hexdigest()
def load(folder):
    def one(name,digest=None):
        p=folder/name
        need(not p.is_symlink() and p.is_file() and p.stat().st_size<1024**2,'chunk path')
        raw=p.read_bytes()
        h=sha(raw);need(digest is None or h==digest,'chunk commitment')
        buf=gzip.decompress(raw)
        need(len(buf)<4*1024**2,'decompressed')
        d=json.loads(buf)
        need(enc(d)==buf,'canonical')
        return d,h
    root,stamp=one('session141.json.gz')
    blocks=root.pop('parts')
    allrows=[]
    need(1<=len(blocks)<=40,'block count')
    for i,(f,offset,n,h) in enumerate(blocks):
        need(f=='meters%02d.json.gz'%i and offset==len(allrows) and 0<n<=2400 and
             (n==2400 or i==len(blocks)-1),'block index')
        block,_=one(f,h)
        need(type(block) is list and len(block)==n,'row count')
        allrows.extend(block)
    return dict(root,energy=allrows),stamp
class Clocks:
    def __init__(self,steps,duration):
        self.pieces=[];self.bounds=[];self.shifts=[0]
        last=delta=0
        for pair in steps:
            ints(pair,2)
            old,new=(v*100 for v in pair)
            need(last<=old<duration*NS and 0<new<duration*NS,'UTC transitions')
            self.pieces.append((last,old,delta))
            self.bounds.append(old+delta)
            delta+=old-new;last=new
            self.shifts.append(delta)
        self.span=duration*NS+delta
        self.pieces.append((last,duration*NS,delta))
    def positions(self,sec):
        when=sec*NS
        ranges=[when+d for a,b,d in self.pieces if a<=when<=b]
        need(ranges,'skipped wall second')
        return min(ranges),max(ranges)
    def cut(self,sec):
        lo,hi=self.positions(sec)
        need(lo==hi,'ambiguous endpoint')
        return lo
    def drift(self,t,wall):
        return abs(wall-(t-self.shifts[bisect_right(self.bounds,t)]))
def check(d):
    keys='kind schema version share duration steps energy status jobs tables events'
    need(set(d)==set(keys.split()) and d['kind']=='PRL relative readings' and d['schema']==141 and
        d['version']=='2.24.0' and d['share']==str(WORK),'identity')
    h=d['duration']
    need(integer(h) and 3*3600<=h<=23*3600 and h%3600==0,'duration')
    clock=Clocks(d['steps'],h)
    cuts=[clock.cut(k) for k in range(0,h+1,3600)]
    ev=d['events'];tables=d['tables'];ps=d['energy'];ss=d['status'];jobs=d['jobs']
    need(len(tables)>=2 and len(ss)==h//30 and len(ps)>2 and ev and jobs,'records')
    counts=[(0,0)];seconds=[];previous=None
    for r in ev:
        ints(r,2)
        t,c=r
        need(0<=c<=4 and (previous is None or t>=previous),'event chronology')
        previous=t;seconds.append(t)
        a,b=counts[-1]
        counts.append((a+int(c==0),b+int(c==2)))
    def spot(t,i):
        need(0<=i<=len(ev) and (not i or ev[i-1][0]<=t) and
             (i==len(ev) or t<=ev[i][0]),'same-second order')
    need(-70<=tables[0][0]<0<tables[1][0] and tables[0][1]==0 and
         tables[-2][0]<=h<tables[-1][0]<=h+70 and tables[-1][1]==len(ev),'boundary tables')
    for j,r in enumerate(tables):
        need(type(r) is list and len(r)==5 and (r[-1] is None or integer(r[-1]) and 0<r[-1]<10**6),'report')
        ints(r[:4],4)
        t,i,a,b,_=r;spot(t,i)
        need(counts[i]==(a,b) and (not j or 0<t-tables[j-1][0]<=70 and i>=tables[j-1][1]),'counter or cadence')
    for i,v in enumerate(jobs):
        ints(v,2);spot(*v)
        need(0<=v[0]<=h and (not i or all(a<=b for a,b in zip(jobs[i-1],v))),'job order')
    need(-2*NS<ps[0][1]<=ps[0][3]<=0 and ps[0][5]==0 and ps[1][3]>0 and
         ps[-2][1]<clock.span<=ps[-1][1]<clock.span+2*NS,'meter coverage')
    drift=[];gaps=[]
    for i,v in enumerate(ps):
        ints(v,15)
        j,a,b,c,wall,e,limit,enforced,w,instant,temp,util,sm,mem,flags=v
        need(j==i and a<=b<=c and c-a<NS//2 and limit==enforced==400000 and
             0<w<2000000 and 0<instant<2000000 and 0<temp<120 and 0<=util<=100 and
             0<sm<30000 and 0<mem<30000 and flags>=0,'power or clocks')
        if i:
            need(ps[i-1][3]<a and ps[i-1][5]<=e,'energy chronology')
            gaps.append(c-ps[i-1][1])
        drift.append(clock.drift(c,wall))
    need(max(gaps)<2*NS and max(drift)<NS//20,'missing power coverage or unmodeled clock step')
    delta=[];ties=0;prior=None
    for j,v in enumerate(ss):
        ints(v,17 if len(v)==17 else 5)
        index,a,b,u,ok=v[:5]
        need((ok==1 and len(v)==17 or ok==0 and len(v)==5) and index==j and
             0<=u-(15+j*30)*NS<NS and 0<a<=b<clock.span and b-a<5*NS and (not j or a>ss[j-1][2]),'poll')
        delta.append(clock.drift(a,u))
        if not ok:continue
        up,good,bad,rate,fee,w,temp,util,sm,mem,ping,online=v[5:]
        need(up>=0 and abs((a-ss[0][1])-up*NS)<2*NS and
             (prior is None or all(r<=s for r,s in zip(prior,v[5:8]))),'miner reset')
        prior=v[5:8]
        need(0<=rate<10**15 and fee==200 and 0<=w<2000 and 0<=temp<120 and 0<=util<=100 and
             0<=sm<30000 and 0<=mem<30000 and 0<=ping<=30000 and online in (0,1),'status values')
        lo=bisect_left(seconds,u//NS);hi=bisect_right(seconds,(u+b-a)//NS)
        need((good,bad) in counts[lo:hi+1],'miner totals disagree with log')
        ties+=int(hi>lo)
    need(ss[0][4:6]==[1,0] and max(delta)<NS//20,'initial status or alignment')
    return clock,cuts,dict(samples=len(ps),polls=len(ss),missing=sum(1-v[4] for v in ss),tables=len(tables),
            shared_seconds=ties,max_meter_gap_ns=max(gaps),max_meter_clock_error_ns=max(drift),
            max_status_clock_error_ns=max(delta),steps=sum(r!=s for r,s in d['steps']),elapsed_ns=clock.span)
def join(ranges):
    output=[]
    for a,b in sorted(ranges):
        if a>=b:continue
        if output and a<=output[-1][1]:output[-1][1]=max(b,output[-1][1])
        else:output.append([a,b])
    return output
def intersect(union,a,b):
    return sum(max(0,min(h,b)-max(a,l)) for l,h in union)
def disruptions(d,c):
    h=d['duration'];p=d['energy'];ev=d['events']
    jobs,wait,low,missing,slow=[],[],[],[],[]
    def before(t):return c.positions(max(0,t))[0]
    def after(t):return c.positions(min(h,t+1))[1]
    markers=[v[1] for v in d['jobs']]
    hit=h
    for i in range(len(ev)-1,-1,-1):
        t,k=ev[i]
        if t>h:continue
        if t<0:break
        if k==0:hit=t
        if k<3:continue
        j=bisect_right(markers,i)
        job=d['jobs'][j][0] if j<len(markers) else h
        jobs.append([before(t),after(job)])
        wait.append([before(t),after(hit)])
    for i,r in enumerate(p):
        if r[11]<95 or r[13]<13000 or r[14]&232:
            low.append([max(p[max(0,i-1)][1],0),min(p[min(i+1,len(p)-1)][3],c.span)])
    for r in d['status']:
        bounds=[max(0,r[1]-30*NS),min(c.span,r[2]+30*NS)]
        if not r[4] or not r[16]:missing.append(bounds)
        elif r[8]<260*10**12 or r[15]>1000:slow.append(bounds)
    for t,_,_,_,rate in d['tables']:
        if rate is None and 0<=t<=h:missing.append([before(t-60),after(t+60)])
    return dict(job=join(jobs),accept=join(wait),hardware=join(low),missing=join(missing),slow=join(slow),
           union=join(jobs+wait+low+missing),expanded=join(jobs+wait+low+missing+slow))
def rate(count,span):
    # MH/s rounded down, no binary floating point.
    return (count*WORK*NS)//(span*10**6)
def segment(d,c,intervals,a,b):
    t=c.cut(a);u=c.cut(b);span=u-t
    events=Counter(k for x,k in d['events'] if a<x<=b)
    good=events[0];gross=good+events[1]+events[2]
    q=[v for v in d['status'] if a*NS<=v[3]<b*NS]
    ok=[v for v in q if v[4] and v[16]]
    need(ok,'no online observation')
    rates=sorted(v[8] for v in ok)
    med2=rates[(len(ok)-1)//2]+rates[len(ok)//2]
    ps=d['energy'];left=max(i for i,v in enumerate(ps) if v[3]<=t)
    right=next(i for i,v in enumerate(ps) if v[1]>=u)
    start=next(i for i,v in enumerate(ps) if v[1]>=t)
    last=max(i for i,v in enumerate(ps) if v[3]<=u)
    outer=ps[right][5]-ps[left][5]
    inner=ps[last][5]-ps[start][5]
    mw=[inner*NS//span,(outer*NS+span-1)//span]
    samples=[v for v in ps if t<=v[2]<u]
    touched={k:intersect(v,t,u) for k,v in intervals.items()}
    need(0<=touched['union']<=touched['expanded']<span and len(samples)>1 and
         0<=inner<=outer and len(q)*30==b-a,'consistency')
    def scenario(ns):
        return dict(add_mhs=(gross*WORK*NS+TRG*ns)//(span*10**6),
                    retain_mhs=rate(gross,span-ns))
    full=[r for r in ok if not intersect(intervals['expanded'],r[1],r[2])]
    steady=sum(r[8] for r in full)//(len(full)*10**6) if full else None
    return dict(window=[a,b],elapsed_ns=span,accepted=good,stale=events[1],invalid=events[2],
        closed=events[3],other=events[4],required=(TRG*span+WORK*NS-1)//(WORK*NS),
        accepted_mhs=rate(good,span),nominal_mhs=rate(good,(b-a)*NS),all_mhs=rate(gross,span),
        polls=len(q),online=len(ok),unavailable=sum(r[4]==0 for r in q),
        api_mhs=sum(rates)//(len(ok)*10**6),api_peak_mhs=rates[-1]//10**6,api_median_mhs=med2//2000000,
        outside_count=len(full),outside_mhs=steady,energy_mJ=[inner,outer],power_mW=mw,
        power_points=len(samples),max_avg_mW=max(v[8] for v in samples),
        max_instant_mW=max(v[9] for v in samples),peak_C=max(v[10] for v in samples),
        low_util=sum(v[11]<95 for v in samples),flag4=sum(bool(v[14]&4) for v in samples),
        touched_ns=touched,union=scenario(touched['union']),expanded=scenario(touched['expanded']))
def analyze(d):
    c,cuts,summary=check(d)
    ranges=disruptions(d,c)
    h=d['duration']
    report=segment(d,c,ranges,0,h)
    hours=[segment(d,c,ranges,a,a+3600) for a in range(0,h,3600)]
    for k in ('elapsed_ns','accepted','stale','invalid','closed','other','polls','online','unavailable','power_points','low_util','flag4'):
        need(report[k]==sum(r[k] for r in hours),'hourly reconciliation')
    for k in ranges:need(report['touched_ns'][k]==sum(r['touched_ns'][k] for r in hours),'union reconciliation')
    return dict(check=summary,all=report,hours=hours,interruptions=ranges,settlement=False,
                causal_effect=None,change_to_device=None,long_term_verdict=None)
def read(folder):
    d,h=load(folder)
    return dict(index=h,analysis=analyze(d))
if __name__=='__main__':
    need(len(sys.argv)==2 and sys.argv[1] in ('--write','--verify'),'offline mode')
    item=read(HERE)
    raw=enc(item)+b'\n'
    p=HERE/'report141.json'
    if sys.argv[1]=='--write':
        with p.open('xb') as f:f.write(raw)
    need(p.read_bytes()==raw,'frozen report')
    x=item['analysis']['all']
    print('Elapsed ns',x['elapsed_ns'],'accepted',x['accepted'],'MH/s',x['accepted_mhs'],'No daily verdict')
