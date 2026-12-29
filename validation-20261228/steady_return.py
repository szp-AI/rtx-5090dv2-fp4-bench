"""Read-only comparison after resuming a user's existing PRL workload.
No archives of this part are given a full-day verdict. The first full UTC
second at least 5 seconds after the recorder starts is frozen as the anchor.
"""
from pathlib import Path
import argparse,json,sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import power_window as p,prl_overlap as m,prl_review as r
from stream_protocol import read,save,need,number,encode
from prl_span import limit
B=10**9
FORMAT='bounded-observation/private-return-1'
FIELDS=('accepted','confirmed','unconfirmed','stale','invalid','errors','session_gap_s','meter_seconds','area_tenths')
def next_second(w):
    need(number(w) and w>0,'clock origin')
    return (w+B-1)//B+5
def one(log,rows,ts,offset,epoch,width):
    begin=offset+epoch;end=begin+width
    need(log.left<=offset<offset+width<=log.right,'PRL coverage')
    value=log.interval(offset,offset+width)
    a,b=p.endpoints(begin*B,ts,rows);c,d=p.endpoints(end*B,ts,rows)
    need(a<b<c<d,'endpoint sequence')
    span=rows[a:d+1]
    timing=m.chronology(span,15,3)[1]
    active=[v for v in span if v[11]>=90]
    result={k:value[k] for k in FIELDS}
    result.update(seconds=width,energy_mJ=[rows[c][4]-rows[b][4],rows[d][4]-rows[a][4]],
       elapsed_ns=[rows[c][1]-rows[b][2],rows[d][2]-rows[a][1]],
       limit_deviations=sum(v[5]!=400000 or v[6]!=400000 for v in span),
       missing=span[-1][0]-span[0][0]+1-len(span),samples=len(span),clock_cuts=len(timing),
       peak_C=max(v[10] for v in span),peak_average_mW=max(v[7] for v in span),
       peak_instant_mW=max(v[8] for v in span),max_gap_ns=max(y[2]-x[1] for x,y in zip(span,span[1:])),
       util90=len(active),flags90=sum(bool(v[14]&4) for v in active))
    return result
def stats(v):
    need(all(number(v[k]) for k in FIELDS+('seconds','samples','missing','peak_C','peak_average_mW',
         'peak_instant_mW','clock_cuts','max_gap_ns','limit_deviations','flags90','util90')),'numbers')
    n=v['confirmed'];s=v['seconds'];a,b=v['energy_mJ'];l,h=v['elapsed_ns']
    need(all(number(x) for x in (a,b,l,h)) and 0<a<=b and 0<l<=h and 0<s<r.DAY and
          v['accepted']==n+v['unconfirmed'] and v['meter_seconds']+v['session_gap_s']<=s and
          v['flags90']<=v['util90']<=v['samples'] and v['limit_deviations']<=v['samples'] and
          v['peak_C']<150 and v['max_gap_ns']>0 and v['samples']>=2,'domain')
    return dict(hours=s/3600,credits=n,target=limit(s),confirmed_th=r.rate(n,s),
       all_reply_th=r.rate(v['accepted']+v['stale']+v['invalid'],s),
       display_th=v['area_tenths']/(10*v['meter_seconds']) if v['meter_seconds'] else None,
       actual_elapsed_th=[r.rate(n,h/B),r.rate(n,l/B)],mean_W=[a*10**6/h,b*10**6/l],
       kWh=[a/3.6e9,b/3.6e9],joules_per_TH=[x*10**9/(r.WORK*n) for x in (a,b)] if n else None,
       complete_day=False,pool_verdict=None)
def verify(doc):
    need(doc['format']==FORMAT and doc['qualified'] is None and doc['work']==r.WORK and
         number(doc['planned_hours']) and 1<=doc['planned_hours']<=23,'scope')
    v=doc['total'];hours=doc['hours']
    need(len(hours)>0 and len(hours)<=doc['planned_hours'] and v['seconds']==3600*len(hours) and
         all(q['seconds']==3600 for q in hours),'exposure')
    for name in FIELDS:need(sum(q[name] for q in hours)==v[name],'hour partition '+name)
    for key in ('energy_mJ','elapsed_ns'):
        need(sum(q[key][0] for q in hours)<=v[key][0]<=v[key][1]<=sum(q[key][1] for q in hours),'nested bounds')
    need(max(q['peak_C'] for q in hours)==v['peak_C'] and
        all(v['limit_deviations']>=q['limit_deviations'] for q in hours),'physical coverage')
    return dict(total=stats(v),hours=list(map(stats,hours)))
def derive(log,rows,meta,epoch,planned,count):
    need(1<=count<=planned<=23 and meta['duration']==planned*3600+150,'frozen length')
    p.guard(rows,meta,B,False)
    t=p.walls(rows,meta)
    origin=next_second(meta['utc_origin_ns'])-epoch
    need(0<=origin,'recent session')
    def scope(k,n):return one(log,rows,t,origin+3600*k,epoch,n*3600)
    out=dict(format=FORMAT,work=r.WORK,planned_hours=planned,qualified=None,
        total=scope(0,count),hours=[scope(i,1) for i in range(count)])
    verify(out)
    return out
def check(folder,source,count):
    plan=read(folder/'plan.json');base=folder/'meter'
    need(plan['schema']==FORMAT and plan['duration']==plan['hours']*3600+150,'observation plan')
    return derive(r.Log(read(source)),m.table(base/'power.csv',m.NVML),read(base/'method.json'),
                  plan['epoch'],plan['hours'],count)
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('folder',type=Path);a.add_argument('source',type=Path);a.add_argument('hours',type=int)
    args=a.parse_args();data=check(args.folder,args.source,args.hours)
    path=args.folder/('return-'+str(args.hours)+'.json')
    if not path.exists():save(path,data,False)
    need(encode(read(path))==encode(data),'stored result')
    print(json.dumps(verify(data)['total']))

