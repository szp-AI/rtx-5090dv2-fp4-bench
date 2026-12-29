"""Independent rates for one single-GPU PRL log bundle. No system access.
Intervals are (left,right] in seconds. No filling gaps with accepted work.
Report scores represent miner acknowledgements. They do not certify payouts.
"""
from collections import Counter
from fractions import Fraction
import math,bisect,gzip,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import fixed_time as fixed
DAY=86400
WORK=2097152*2**32
SCALE=10**12
GOAL=400
TARGET=(GOAL*SCALE*DAY+WORK-1)//WORK
def require(q,s):
    if not q:raise ValueError(s)
def rate(n,d=DAY):
    return n*WORK/(d*SCALE)
def quant(data,p):
    return sorted(data)[max(0,math.ceil(p*len(data))-1)] if data else None
def dist(data):
    if not data:return dict(n=0)
    return dict(n=len(data),mean=sum(data)/len(data),lo=min(data),p05=quant(data,.05),
                median=quant(data,.5),p95=quant(data,.95),p99=quant(data,.99),hi=max(data))
def bounds(n,d):
    # Exact central interval for a fixed exposure under Poisson sampling.
    # Compute a tail in log-space, stable for large counts.
    def invert(k,p):
        def cdf(m):
            val=1.
            for i in range(1,k+1):val=1.+val*i/m
            return math.exp(-m+k*math.log(m)-math.lgamma(k+1)+math.log(val))
        lo=max(0.,k-12*math.sqrt(k+1));hi=k+12*math.sqrt(k+1)+12
        for _ in range(62):
            z=(lo+hi)/2
            if cdf(z)<p:hi=z
            else:lo=z
        return rate((lo+hi)/2,d)
    return [invert(n-1,.975) if n else 0.,invert(n,.025)]
def validate(d):
    require(d['schema']=='peakminer-numeric-1' and type(d['unit']) is int and d['unit']==WORK,'format')
    parts=d['parts'];prev=0
    for p in parts:
        a=p['first'];z=p['last']
        require(prev<=a<=z and len(p['jobs'])>0,'overlap/empty job set');prev=z
        require(not p['outcomes'] or p['reports'],'reportless outcomes')
        require(bool(p['reports'])==bool(p['version']),'version')
        for series in [p['jobs'],[r[0] for r in p['reports']],[r[0] for r in p['outcomes']]]:
            require(all(type(t)==int and a<=t<=z for t in series) and series==sorted(series),'time scope')
        require(all(0<b[0]-a[0]<=70 for a,b in zip(p['reports'],p['reports'][1:])),'report gap')
        require(all(x[2]<=y[2] and x[3]<=y[3] for x,y in zip(p['reports'],p['reports'][1:])),'counter decrease')
        ok=[];bad=[];prefix=[0]
        for t,k,lat,effort in p['outcomes']:
            require(k in ('ok','invalid','stale','closed','error'),'outcome')
            if k=='ok':
                require(type(lat)==int and lat>=0 and p['jobs'][0]<=t,'accepted')
                ok.append(t)
            if k=='invalid':bad.append(t)
            if k in ('ok','invalid'):prefix.append(len(ok))
        for r in p['reports']:
            require(len(r)==10 and (r[1] is None or 0<=r[1]<50000),'meter scope')
            for h,v in ((r[2],ok),(r[3],bad)):
                require(type(h) is int and bisect.bisect_left(v,r[0])<=h<=bisect.bisect_right(v,r[0]),'cumulative counter')
            # Both counters must be attainable at one point in the ordered log.
            require(prefix[r[2]+r[3]]==r[2],'incompatible cumulative counters')
    require(parts and parts[0]['first']==0,'start')
def rolling(parts,L,R):
    # Each accepted share is present in every window ending during [t,t+DAY).
    # Sweep both boundaries in one pass over change points, retaining ties.
    require(R-L>=DAY,'duration')
    step=Counter()
    step[L+DAY]+=0;step[R+1]+=0
    for p in parts:
        for t,k,*_ in p['outcomes']:
            if k!='ok' or not L<t<=R:continue
            step[max(t,L+DAY)]+=1;step[min(t+DAY,R+1)]-=1
    x=sorted(step);cnt=0;hist=Counter();best=-1
    for t,q in zip(x,x[1:]):
        cnt+=step[t];hist[cnt]+=q-t
        if cnt>best:best=cnt;end=t
    windows=R-L-DAY+1
    require(sum(hist.values())==windows and cnt+step[x[-1]]==0,'rolling identity')
    med=sorted(hist)[0];nc=0
    for k,v in sorted(hist.items()):
        nc+=v
        if 2*nc>=windows:med=k;break
    return dict(span_s=R-L,windows=windows,minimum=min(hist),median=med,maximum=best,
                best_end=end,maximum_th=rate(best),pass_count=sum(v for k,v in hist.items() if k>=TARGET))
class Log:
    def __init__(self,source):
        validate(source)
        self.binding=fixed.verify(source)
        self.parts=ps=source['parts']
        self.tails=[]
        self.supported=[]
        for p in ps:
            n=p['reports'][-1][2] if p['reports'] else 0
            ok=[r for r in p['outcomes'] if r[1]=='ok']
            self.tails.extend(v[0] for v in ok[n:])
            self.supported.append(dict(p,outcomes=ok[:n]))
        self.events=[r for p in ps for r in p['outcomes']]
        self.receipts=[r[0] for r in self.events]
        self.left=ps[0]['reports'][0][0];self.right=ps[-1]['reports'][-1][0]
    def interval(self,L,R,detail=False):
        require(0<=L<R<=self.parts[-1]['last'],'measurement endpoints')
        sl=slice(bisect.bisect_right(self.receipts,L),bisect.bisect_right(self.receipts,R))
        events=self.events[sl];counts=Counter(e[1] for e in events)
        cover=0;base=0;active=0;levels=[];tags=set();segments=0
        for p in self.parts:
            if p['first']>=R or p['last']<=L:continue
            segments+=1;tags.add(p['version'] or 'unreported')
            active+=min(p['last'],R)-max(p['first'],L)
            for a,b in zip(p['reports'],p['reports'][1:]):
                secs=min(R,b[0])-max(L,a[0])
                if secs>0 and b[1] is not None:
                    base+=secs*b[1];cover+=secs;levels.append(b)
        s=R-L;ack=counts['ok'];outcomes=ack+counts['stale']+counts['invalid']
        require(0<=cover<=active<=s,'timeline')
        tail=bisect.bisect_right(self.tails,R)-bisect.bisect_right(self.tails,L)
        require(0<=tail<=ack,'unconfirmed')
        z=dict(left=L,right=R,seconds=s,versions=sorted(tags),sessions=segments,accepted=ack,
               confirmed=ack-tail,unconfirmed=tail,confirmed_th=rate(ack-tail,s),
               stale=counts['stale'],invalid=counts['invalid'],errors=counts['closed']+counts['error'],
               closed=counts['closed'],accepted_th=rate(ack,s),including_all_th=rate(outcomes,s),
               area_tenths=base,meter_seconds=cover,session_gap_s=s-active,
               unpaired_s=active-cover,display_th=base/(10*cover) if cover else None)
        if detail:
            z['accepted_latency_ms']=dist([v[2] for v in events if v[1]=='ok'])
            z['meter']={name:dist([v[j] for v in levels]) for name,j in [('temp_C',4),('fan_pct',5),('power_w',6),('mem_mhz',7),('sm_mhz',8)]}
            z['jobs']=sum(bisect.bisect_right(p['jobs'],R)-bisect.bisect_right(p['jobs'],L) for p in self.parts)
            z['modeled_95_th']=bounds(ack,s)
            z['required_receipts']=(s*GOAL*SCALE+WORK-1)//WORK
            z['verified_local_day']=s==DAY and ack-tail>=TARGET
            z['await_tail_confirmation']=s==DAY and ack>=TARGET and ack-tail<TARGET
        return z
    def audit(self,anchor):
        ps=self.parts;L=self.left;R=self.right
        if self.binding:
            fixed.require_plan(self.binding,self.binding['epoch'],*fixed.OFFSETS)
            require(type(anchor) is int and anchor in fixed.OFFSETS,'undeclared day start')
        fixed_end=min(R,anchor+DAY)
        require(L<=anchor<fixed_end,'anchor')
        result=dict(first=L,last=R,day_minimum=TARGET,sessions=len(ps),all_history=self.interval(L,R,True),
                    fixed=self.interval(anchor,fixed_end,True),fixed_complete=fixed_end==anchor+DAY,
                    latest=self.interval(R-DAY,R,True),series={},disjoint=[],hourly=[])
        if self.binding:
            result.update(time_plan=fixed.plan_fields(),source_hash=self.binding['source_hash'])
        for name,group in [('pooled',ps)]+[(tag,[p for p in ps if p['version']==tag]) for tag in sorted(set(p['version'] for p in ps if p['version']))]:
            start=group[0]['reports'][0][0];end=group[-1]['reports'][-1][0]
            if end-start<DAY:continue
            if name!='pooled':
                require(all(not p['outcomes'] or p['version']==name for p in ps if start<p['last'] and end>p['first']),'version interruption')
            b=rolling(group,start,end)
            best=self.interval(b['best_end']-DAY,b['best_end'])
            require(best['accepted']==b['maximum'],'best reconstruction')
            confirmed=[p for p in self.supported if name=='pooled' or p['version']==name]
            checked=rolling(confirmed,start,end)
            require(checked['maximum']<=b['maximum'] and checked['pass_count']<=b['pass_count'],'supported')
            result['series'][name]=dict(distribution=b,confirmed_distribution=checked,peak=best,whole=self.interval(start,end,True))
        for l in range(anchor,fixed_end,3600):result['hourly'].append(self.interval(l,min(l+3600,fixed_end)))
        for l in range(fixed_end-DAY,L-1,-DAY):result['disjoint'].append(self.interval(l,l+DAY))
        require(sum(x['accepted'] for x in result['hourly'])==result['fixed']['accepted'],'hour sum')
        return result
def read(source):
    return json.loads(gzip.decompress(Path(source).read_bytes()))
if __name__=='__main__':
    d=Log(read(sys.argv[1])).audit(int(sys.argv[2]))
    Path(sys.argv[3]).write_bytes(json.dumps(d,indent=2,allow_nan=False).encode())
    for k,v in d['series'].items():print(k,v['distribution'])
    print('Fixed',d['fixed_complete'],d['fixed'])
