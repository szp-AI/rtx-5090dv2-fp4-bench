"""Extra diagnostics for recorded R61 batches. No device access or promotion.
Check scoped CUDA time against the enclosing synchronized host interval.
Audit energy call brackets, including possible rechecks before a query.
"""
from pathlib import Path
import sys,gzip,json
root=Path(__file__).resolve().parent
NS=10**9
def need(v,k):
    if not v:raise ValueError(k)
def numeral(x):return type(x) is int and 0<=x<2**53
def timing(rows):
    last=0;evt=wall=0;diff=[]
    for r in rows:
        a,b,x,y,z,e=(r[k] for k in ('begin_ns','end_ns','include_start','checked_ns','wall_ns','event_ns'))
        need(all(numeral(v) for v in (a,b,x,y,z,e)) and last<=x<=a<b<=y and z==b-a and e>0,'single stream')
        last=y;evt+=e;wall+=z
        diff.append(e-z)
    need(diff and wall<=rows[-1]['checked_ns']-rows[0]['include_start'],'duration')
    limits=[0,1000,100000,1000000]
    return dict(batches=len(rows),event_ns=evt,wall_ns=wall,largest_event_minus_wall_ns=max(diff),
       margins_ns=limits,over=[sum(v>m for v in diff) for m in limits],
       sum_over=[evt>wall+len(rows)*m for m in limits])
def gap(samples,start,end):
    need(numeral(start) and numeral(end) and start<end,'measured time')
    for i,r in enumerate(samples):
        a,x,y,b=(r[k] for k in ('start_ns','e0_ns','e1_ns','sample_ns'))
        need(all(numeral(t) for t in (a,x,y,b)) and a<=x<=y<=b and
            (not i or samples[i-1]['sample_ns']<a),'energy times')
    before=[i for i,x in enumerate(samples) if x['e1_ns']<=start]
    after=[i for i,x in enumerate(samples) if x['e0_ns']>=end]
    need(before and after,'uncovered energy interval')
    l=before[-1];u=after[0]
    edges=list(zip(samples[l:u],samples[l+1:u+1]))
    upper=[b['e1_ns']-a['e0_ns'] for a,b in edges]
    lower=[b['e0_ns']-a['e1_ns'] for a,b in edges]
    worst=max(upper)
    return dict(bracket=[l,u],max_entry_gap_ns=max(b['start_ns']-a['start_ns'] for a,b in edges),
         max_lower_ns=max(lower),max_upper_ns=worst,worst_edge=l+upper.index(worst),
         possibly_over_one_s=sum(t>NS for t in upper),certainly_over_one_s=sum(t>NS for t in lower),
         one_second='covered' if worst<=NS else ('exceeded' if max(lower)>NS else 'uncertain'))
def phase(record,first):
    rows=record['rows'];r=rows[first:]
    return dict(whole=timing(rows),active=timing(r),
         energy=gap(record['samples'],r[0]['include_start'],r[-1]['checked_ns']),qualification=None)
def calculate(d):
    def read(name):return json.loads(gzip.decompress((d/name).read_bytes()))
    a=read('measured.json.gz');b=read('paired.json.gz')
    need(len(a['rows'])==100 and len(b['rows'])==82 and a['complete'] is True and b['complete'] is True,'scope')
    return dict(screen=phase(a,20),balance=phase(b,2))
if __name__=='__main__':
    args=sys.argv[1:]
    d=Path(args[0]) if args else root
    z=calculate(d)
    if not args:need(json.loads((d/'timing.json').read_bytes())==z,'changed diagnostics')
    print(json.dumps(z,separators=(',',':'),sort_keys=True))
