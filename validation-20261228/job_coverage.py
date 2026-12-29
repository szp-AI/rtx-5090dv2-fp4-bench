"""Count possible duplicated downtime from repeated local job announcements.
Public output is a small histogram and counts only. Never reports payout.
"""
import sys,argparse,json
from bisect import bisect_left,bisect_right
from pathlib import Path
from collections import defaultdict
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import prl_headroom as h,prl_review as r,prl_overlap as m,power_window as pw
from stream_protocol import encode,read,sha,save,number,need,NS
FORMAT='post-job-coverage/1'
LIMIT=32
def gap_counts(jobs,width):
    need(all(number(v) and 0<v<=width for v in jobs) and jobs==sorted(jobs),'chronology')
    # Include one hypothetical announcement at 0. Even a real update just
    # before the interval cannot contribute more carry-in than this.
    values=[0,*jobs,width]
    lengths=[v-u for u,v in zip(values,values[1:])]
    return [sum(g>=k for g in lengths) for k in range(1,LIMIT+1)]
def union_ms(curve,ms):
    need(number(ms) and ms<=len(curve)*1000,'exposure')
    n,part=divmod(ms,1000)
    return sum(curve[:n])*1000+(curve[n]*part if part else 0)
def cost(d):
    day=h.get(d['day'])
    replies=sum(d['outcomes'][:2])
    gap=day['unpaired_s']+day['session_gap_s']+d['restart_credit_s']
    credited_ms=1000*gap+d['ok_ms']+d['other_ms']
    return replies*r.WORK+credited_ms*r.GOAL*(r.SCALE//1000)
def minimal(curve,d):
    target=r.GOAL*r.SCALE*r.DAY
    limit=r.GOAL*(r.SCALE//1000)
    deficit=target-cost(d)
    if deficit<=0:return 0
    cumulative=0
    for j,slope in enumerate(curve):
        gain=1000*slope*limit
        if cumulative+gain>=deficit:
            den=slope*limit
            return j*1000+(deficit-cumulative+den-1)//den
        cumulative+=gain
    return None
def evaluate(curve,d):
    need(len(curve)==LIMIT and all(number(x) for x in curve) and sum(curve)<=r.DAY
         and curve==sorted(curve,reverse=True) and curve[0]<=1+d['job_count'],'gap bins')
    total=cost(d)
    def estimate(ms):
        return (total+union_ms(curve,ms)*r.GOAL*(r.SCALE//1000))/(r.DAY*r.SCALE)
    required=minimal(curve,d)
    if required is not None:
        need(estimate(required)>=r.GOAL and (not required or estimate(required-1)<r.GOAL),'minimum')
    return dict(minimum_ms=required,rate0=estimate(0),at_12240=[estimate(12240+offset) for offset in (0,1000,2000)],
             seconds_12240=[union_ms(curve,12240+j)/1000 for j in (0,1000,2000)])
def instruments(log,L,R,epoch,records,meta,index):
    pw.guard(records,meta,pw.STEPS[index])
    select=[(v,q['first'],q['last']) for q in log.parts for v in q['jobs'] if L<v<=R]
    stamps=[v for v,a,b in select]
    grid=defaultdict(list)
    for j,t in enumerate(pw.walls(records,meta)):grid[t//NS-epoch].append(j)
    def summarize(xs):
        return dict(jobs=len(xs),readings=6*len(xs),total_pct=sum(map(sum,xs)),
           high=sum(u>=90 for v in xs for u in v),any_high=sum(max(v)>=90 for v in xs),
           all_high=sum(min(v)>=90 for v in xs),zero=sum(u==0 for v in xs for u in v))
    pre=[];post=[];isolated=0
    for t,lo,hi in select:
        if t-12<max(lo,L) or t+12>min(hi,R) or bisect_right(stamps,t+12)-bisect_left(stamps,t-12)!=1:
            continue
        isolated+=1
        keys=[grid.get(s,[]) for s in range(t-10,t+10)]
        if any(len(v)!=1 for v in keys):continue
        i=keys[0][0]
        if [v[0] for v in keys]!=list(range(i,i+20)):continue
        q=records[i:i+20]
        if any(u[5]!=400000 or u[6]!=400000 for u in q):continue
        if any(y[0]!=x[0]+1 or abs(y[3]-x[3]-pw.STEPS[index])>pw.LOCAL or
               abs(y[15]-x[15]-(y[3]-x[3]))>pw.LOCAL for x,y in zip(q,q[1:])):continue
        pre.append([v[11] for v in q[:6]]);post.append([v[11] for v in q[-6:]])
    return dict(announcements=len(stamps),isolated=isolated,before=summarize(pre),after=summarize(post))
def inputs():
    return read(root/'production_days.json'),read(root/'prl_headroom.json')
def build(data,epoch,meter_paths):
    log=r.Log(data)
    days,d=inputs()
    h.verify(d,days)
    L=days['plan']['fixed'];R=L+r.DAY
    fixed=h.collect(log.parts,L,R)
    need(dict(day=h.numeric(log.interval(L,R)),**fixed)==d['fixed'],'base scope')
    events=[v-L for q in log.parts for v in q['jobs'] if L<v<=R]
    curve=gap_counts(events,r.DAY)
    stats=[instruments(log,L,R,epoch,m.table(f,m.NVML),read(method),i)
           for i,(f,method) in enumerate(meter_paths)]
    return dict(format=FORMAT,basis=sha(encode(d)),curve=curve,analysis=evaluate(curve,d['fixed']),meters=stats)
def checkmeter(t):
    a,b=t['before'],t['after']
    need(a['jobs']==b['jobs']<=t['isolated']<=t['announcements'],'sample')
    for v in (a,b):
        n=v['readings'];high=v['high']
        need(all(number(k) for k in v.values()) and n==v['jobs']*6 and
           v['all_high']<=v['any_high']<=min(high,v['jobs']) and high<=6*v['any_high'] and
           high+v['zero']<=n and high*90<=v['total_pct']<=high*100+(n-high-v['zero'])*89,'counts')
def verify(z):
    days,d=inputs()
    h.verify(d,days)
    need(z['format']==FORMAT and z['basis']==sha(encode(d)) and
         encode(z['analysis'])==encode(evaluate(z['curve'],d['fixed'])),'source')
    need(len(z['meters'])==2,'readers')
    for v in z['meters']:
        need(v['announcements']==d['fixed']['job_count'],'job count')
        checkmeter(v)
    need(z['meters'][0]['isolated']==z['meters'][1]['isolated'],'same jobs')
    return z['analysis']
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--source',nargs=6,metavar=('DATA','FIRST','METHOD1','SECOND','METHOD2','EPOCH'))
    v=a.parse_args();path=root/'job_coverage.json'
    if v.source:
        data,one,a,two,b,epoch=v.source
        z=build(read(Path(data)),int(epoch),[(Path(one),Path(a)),(Path(two),Path(b))])
        verify(z)
        if not path.exists():save(path,z,False)
        need(encode(read(path))==encode(z),'source comparison')
    print(json.dumps(verify(read(path)),allow_nan=False))
