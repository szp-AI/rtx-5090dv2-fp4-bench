"""Historical same-process power reading contrast. No device interface.
Exploratory matched exposures only. Estimates do not identify a causal effect.
"""
from pathlib import Path
import sys,math,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from prl_review import Log,rate,require,read
HOURS=(1,3,6,12,18,20)
FIELDS='seconds reports accepted stale invalid errors meter_tenths watt sm mem temp fan same_mem_s same_mem_tenths'.split()
def extract(source):
    log=Log(source)
    p=log.parts[0];r=p['reports']
    require(p['version']=='2.22.7' and len(r)>2400,'session')
    # Find one persistent step, using only power. Ignore the two neighboring
    # minutes on either side. Do not optimize the boundary using receipts.
    cuts=[i for i in range(60,len(r)-62) if r[i][6]<430 and r[i-1][6]>=430 and
          min(v[6] for v in r[i-60:i])>=430 and max(v[6] for v in r[i+2:i+62])<=410]
    require(len(cuts)==1,'ambiguous transition')
    point=r[cuts[0]][0]
    def take(l,u):
        x=log.interval(l,u)
        # Logging cadence can be 56 to 60 s. Weight every reading by its
        # overlap with the selected window, including the final fraction.
        q=[(min(v[0],u)-max(a[0],l),v) for a,v in zip(r,r[1:]) if a[0]<u and v[0]>l]
        require(x['seconds']==x['meter_seconds']==sum(t for t,v in q)==u-l and
                all(0<t<=70 and v[1] is not None for t,v in q) and
                x['area_tenths']==sum(t*v[1] for t,v in q),'weighted grid')
        same=[(t,v[1]) for t,v in q if v[7]==13801]
        return [u-l,len(q),*[x[k] for k in ('accepted','stale','invalid','errors')],
                *[sum(t*v[i] for t,v in q) for i in (1,6,8,7,4,5)],sum(t for t,v in same),sum(t*v for t,v in same)]
    def pair(h,gap):
        t=h*3600
        return [take(point-gap-t,point-gap),take(point+gap,point+gap+t)]
    return dict(version=p['version'],fields=FIELDS,threshold_W=430,excluded_each_side_s=120,hours=HOURS,
                pairs=[pair(h,120) for h in HOURS],sensitivity_18h_600s=pair(18,600))
def lower_tail(n,k,p):
    if k<0:return 0.
    if p<=0:return 1.
    if p>=1:return float(k>=n)
    # Recurrence relative to term k. Active bisection is within the body
    # or the low-mass tail. Use a complement on the other side of the mode.
    if k>=n:return 1.
    if k>n*p:return 1.-lower_tail(n,n-k-1,1-p)
    head=math.lgamma(n+1)-math.lgamma(k+1)-math.lgamma(n-k+1)+k*math.log(p)+(n-k)*math.log1p(-p)
    term=agg=1.
    for j in range(k,0,-1):
        term*=(1-p)*j/(p*(n-j+1))
        agg+=term
        if term<agg*1e-16:break
    return math.exp(head)*agg
def ratio95(high,low):
    # Equal exposures. Conditional exact central binomial interval, transformed
    # to an incidence-rate ratio. It ignores autocorrelation and selection.
    require(high>0 and low>0,'counts')
    n=high+low
    def solve(k,p):
        lo=0.;hi=1.
        for _ in range(64):
            x=(hi+lo)/2
            if lower_tail(n,k,x)<p:hi=x
            else:lo=x
        q=(lo+hi)/2
        return q/(1-q)
    return [solve(high-1,.975),solve(high,.025)]
def decode(pair,h):
    a,b=[dict(zip(FIELDS,line,strict=True)) for line in pair]
    out=[]
    for v in a,b:
        n=v['reports'];s=v['seconds']
        require(n*70>=s==h*3600 and all(type(x)==int and x>=0 for x in v.values()) and 0<v['same_mem_s']<=s,'bin')
        out.append(dict(receipts=v['accepted'],reported=v['meter_tenths']/(10*s),effective=rate(v['accepted'],s),
             same_mem_reported=v['same_mem_tenths']/(10*v['same_mem_s']),same_mem_s=v['same_mem_s'],
             **{k:v[k]/s for k in ('watt','sm','mem','temp','fan')}))
    x,y=out
    require(x['watt']>430>y['watt'] and x['receipts']>0 and y['receipts']>0,'power/no data')
    return dict(hours=h,high=x,low=y,higher_by_percent={k:100*(x[k]/y[k]-1) for k in ('watt','reported','effective','same_mem_reported')},
                modeled_ratio95=ratio95(x['receipts'],y['receipts']))
def validate(d):
    require(d['version']=='2.22.7' and tuple(d['hours'])==HOURS and d['fields']==FIELDS and
             d['threshold_W']==430 and d['excluded_each_side_s']==120,'identity')
    items=[decode(p,h) for p,h in zip(d['pairs'],HOURS,strict=True)]
    for x,y in zip(d['pairs'],d['pairs'][1:]):
        require(all(u<=v for a,b in zip(x,y) for u,v in zip(a,b)),'nested sums')
    extra=decode(d['sensitivity_18h_600s'],18)
    return items,extra
if __name__=='__main__':
    path=root/'power_history.json'
    if len(sys.argv)>1:
        d=extract(read(sys.argv[1]));validate(d)
        if not path.exists():
            with path.open('xb') as f:f.write((json.dumps(d,separators=(',',':'))+'\n').encode('ascii'))
        require(json.loads(path.read_bytes())==json.loads(json.dumps(d)),'reconstruction')
    items,b=validate(json.loads(path.read_bytes()))
    for v in items+[b]:
        print(v['hours'],*[round(x,3) for x in v['higher_by_percent'].values()],*[round(x,5) for x in v['modeled_ratio95']])
    print('Primary descriptive contrast',items[-1])
