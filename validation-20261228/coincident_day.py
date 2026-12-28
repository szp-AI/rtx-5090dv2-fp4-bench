"""Compare numeric PRL receipts to exactly the same 86,400 elapsed seconds
as a board-energy difference. Offline. Assumptions and boundary sensitivity
are part of the result. A miner acknowledgement cannot establish a payout.
"""
from pathlib import Path
import sys,json,bisect,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import power_window as p
import fixed_time as fixed
from prl_review import require,read,Log,WORK,GOAL,DAY,SCALE,TARGET,rate
from prl_overlap import table,NVML,B
UNCERTAIN=(0,1,5)
def bracket(x,y,a,b,doc):
    z=doc['elapsed_day']
    i=z['left'];j,k=z['right']
    require(1<=i<len(x)-1 and 0<j<k<len(y)-1,'clock day bounds')
    # Monotone energy timestamp at x[i] lies in the NVML call. At the
    # opposite endpoint two disjoint readings enclose that timestamp + 1 d.
    lo,hi=[doc['calibration'][key] for key in ('origin_lo_ns','origin_hi_ns')]
    require(hi+y[j][2]<x[i][1]+DAY*B and x[i][2]+DAY*B<lo+y[k][1],'monotone endpoint not enclosed')
    require(y[k][2]-y[j][1]<4*B,'wide end bracket')
    def band(rows,u,l,h):
        low=u[l]-(rows[l][3]-rows[l][1])-p.LOCAL
        high=u[h]+p.LOCAL
        require(0<high-low<5*B,'time band')
        require(all(0<u[r+1]-u[r] and abs((u[r+1]-u[r])-(rows[r+1][3]-rows[r][3]))<=p.LOCAL
                    for r in range(l-1,h+1)),'clock step adjacent to boundary')
        require(max(u[:l])+p.LOCAL<low and high<min(u[h+1:])-p.LOCAL,'ambiguity at edge')
        return [low,high]
    left=band(x,a,i,i);right=band(y,b,j,k)
    require(max(a)<right[0] and min(b)>left[1],'trace order')
    return left,right
def count_at(hits,left,right,grace):
    # A log label t in s is treated as [t - grace, t + 1 + grace).
    # Conservative inequalities retain the integer nanosecond endpoint.
    l0,l1=left;r0,r1=right
    require(0<l0<=l1<r0<=r1 and type(grace) is int and grace>=0,'window')
    d=grace*B
    sure=possible=0
    for t in hits:
        a=t*B-d;b=(t+1)*B+d
        sure+=a>l1 and b<=r0
        possible+=b>l0 and a<=r1
    # Independently derive half-open integer ranges, using sorted second labels.
    def amount(low,high):
        return bisect.bisect_left(hits,high)-bisect.bisect_left(hits,low)
    require(sure==amount((l1+d)//B+1,(r0-d)//B) and
            possible==amount((l0-d)//B,(r1+d)//B+1),'second rounding')
    require(0<=sure<=possible,'counting')
    return [sure,possible]
def public_result(nv,edges,counts,utc_accepted,token,supported,confirmed):
    a,b=edges
    return dict(schema='prl-board-elapsed-2',seconds=DAY,work=WORK,goal=GOAL,plan=fixed.plan_fields(token),
        elapsed_supported=supported,utc_confirmed=confirmed,
        utc_duration_ns=[b[0]-a[1],b[1]-a[0]],edge_width_ns=[q[1]-q[0] for q in edges],
        utc_accepted=utc_accepted,elapsed_accepted=counts,extra_second_errors=list(UNCERTAIN),
        energy_mJ=nv['elapsed_day']['energy_mJ'],utc_energy_mJ=nv['utc_window']['energy_mJ'],
        utc_elapsed_ns=nv['utc_window']['elapsed_ns'],
        matched_limit_coverage=nv['all_limits_sampled_400'],
        samples=[v['samples'] for v in nv['whole']],missing=[v['missing'] for v in nv['whole']],
        deviations=[v['limit_deviations'] for v in nv['whole']],worst_gap_ns=[v['max_gap_ns'] for v in nv['whole']],
        min_temp_C=min(v['min_C'] for v in nv['whole']),peak_temp_C=max(v['max_C'] for v in nv['whole']),
        max_instant_mW=max(v['peak_instant_mW'] for v in nv['whole']),
        max_average_mW=max(v['peak_average_mW'] for v in nv['whole']),
        jumps=nv['calibration']['cuts'])
def verify(v,demo_id=None):
    require(v['plan']==fixed.plan_fields(demo_id or fixed.TOKEN) and type(v['work']) is int,'interval plan')
    require(v['schema']=='prl-board-elapsed-2' and (v['seconds'],v['work'],v['goal'])==(DAY,WORK,GOAL),'unit')
    require(v['extra_second_errors']==list(UNCERTAIN),'sensitivity grid')
    for k in ('utc_duration_ns','edge_width_ns','energy_mJ','utc_energy_mJ','utc_elapsed_ns','samples','missing',
              'deviations','worst_gap_ns','jumps'):
        require(len(v[k])==2 and all(type(j) is int and j>=0 for j in v[k]),'field '+k)
    for k in ('utc_duration_ns','energy_mJ','utc_energy_mJ','utc_elapsed_ns'):
        require(0<v[k][0]<=v[k][1],'bounds '+k)
    require(v['utc_duration_ns'][1]-v['utc_duration_ns'][0]==sum(v['edge_width_ns']),'elapsed relationship')
    require(0<min(v['edge_width_ns'])<=max(v['edge_width_ns'])<5*B,'edge width')
    require(v['matched_limit_coverage'] is (not any(v['missing']+v['deviations']) and max(v['worst_gap_ns'])<2*B),'coverage')
    require(all(type(v[k]) is int and 0<=v[k] for k in ['utc_accepted','min_temp_C','peak_temp_C','max_instant_mW','max_average_mW']),'types')
    require(v['min_temp_C']<=v['peak_temp_C']<150 and max(v['max_instant_mW'],v['max_average_mW'])<2_000_000 and
       all(a>10 and b<=a and 0<c for a,b,c in zip(v['samples'],v['deviations'],v['worst_gap_ns'])),'measurements')
    elo,ehi=v['energy_mJ'];ulo,uhi=v['utc_energy_mJ'];dlo,dhi=v['utc_elapsed_ns']
    require(type(v['utc_confirmed']) is int and 0<=v['utc_confirmed']<=v['utc_accepted'],'confirmed UTC')
    result=[];prev=None
    for g,(n,m),(a,b) in zip(UNCERTAIN,v['elapsed_accepted'],v['elapsed_supported'],strict=True):
        require(type(n) is type(m) is int and 0<=n<=m,'receipt bounds')
        require(type(a) is type(b) is int and 0<=a<=b<=m and a<=n and n-a<=m-b,'supported subset')
        if prev:require(n<=prev[0]<=prev[1]<=m and a<=prev[2]<=prev[3]<=b and n-a<=prev[0]-prev[2]
                         and m-b>=prev[1]-prev[3],'nested changes')
        prev=n,m,a,b
        result.append(dict(seconds_uncertainty=g,acknowledgements=[n,m],accepted_th=[rate(n),rate(m)],
            board_joule_per_accepted_TH=[elo*10**9/(m*WORK) if m else None,ehi*10**9/(n*WORK) if n else None],
            supported_count=[a,b],supported_th=[rate(a),rate(b)],
            certain_at_goal=a>=TARGET,possible_at_goal=m>=TARGET,shortfall_at_best=max(0,TARGET-m)))
    return dict(elapsed_day=result,mean_W=[e/(DAY*1000) for e in (elo,ehi)],
           board_kWh=[e/3.6e9 for e in (elo,ehi)],reference_J_per_TH=400/GOAL,
           utc_window=dict(reported_th=rate(v['utc_accepted']),utc_mean_W=[ulo*1e6/dhi,uhi*1e6/dlo],
              elapsed_seconds=[dlo/B,dhi/B]),limit_checks=v['matched_limit_coverage'])
def build(path,epoch,first,second,anchor,doc,demo=False):
    source=read(path);log=Log(source)
    token=fixed.require_plan(log.binding,epoch,fixed.PRIMARY,anchor-epoch,demo)
    require(p.evaluate(first,second,anchor*B)==doc,'verified dual trace')
    x,y=[table(q/'power.csv',NVML) for q in [first,second]]
    a,b=[p.walls(rows,json.loads((q/'method.json').read_bytes())) for q,rows in zip([first,second],[x,y])]
    left,right=bracket(x,y,a,b,doc)
    require((epoch+log.left+max(UNCERTAIN)+1)*B<left[0] and right[1]<(epoch+log.right-max(UNCERTAIN)-1)*B,'both edges require coverage')
    hits=[t+epoch for t,k,*_ in log.events if k=='ok']
    counts=[count_at(hits,left,right,t) for t in UNCERTAIN]
    approved=[t+epoch for part in log.supported for t,*_ in part['outcomes']]
    guarded=[count_at(approved,left,right,t) for t in UNCERTAIN]
    row=log.interval(anchor-epoch,anchor-epoch+DAY)
    v=public_result(doc,(left,right),counts,row['accepted'],token,guarded,row['confirmed'])
    verify(v,token if demo else None)
    return v
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('summary',type=Path)
    a.add_argument('--from-traces',nargs=6,metavar=('LOG','EPOCH','FIRST','SECOND','ANCHOR','ENERGY'))
    g=a.parse_args()
    if g.from_traces:
        z,e,f,h,u,d=g.from_traces
        report=build(Path(z),int(e),Path(f),Path(h),int(u),json.loads(Path(d).read_bytes()))
        if not g.summary.exists():
            with g.summary.open('xb') as fl:fl.write(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
        require(report==json.loads(g.summary.read_bytes()),'published report')
    print(json.dumps(verify(json.loads(g.summary.read_bytes())),indent=2))

