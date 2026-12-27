"""Aggregate-only rolling PRL exclusion and observed FP4 timing-model controls. CPU only."""
from pathlib import Path
from itertools import permutations
from bisect import bisect_right
from collections import Counter
import sys,json,hashlib
root=Path(__file__).resolve().parent
old=root.parent/'r46'
def need(x,msg):
    if not x:raise ValueError(msg)
def fixed(path,digest):
    need(not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest()==digest,path.name)
fixed(old/'markers.py','a77722b639ca4bcbcf3b5fb58ba436973a3f89659f3fa9e71549450d889e4b7d')
sys.path.insert(0,str(old))
import markers as m
DAY=86400
STEP=21600
UNIT=2097152*(1<<32)
FIELDS=['accepted','stale','invalid','ERROR']
def verify_files():
    want={'.gitattributes','LICENSE','README.md','reconcile.py','test_controls.py','check.cjs','six_hours.json','analysis.json.gz'}
    for line in (root/'SHA256SUMS').read_text('ascii').splitlines():
        digest,f=line.split('  ')
        need(f in want,'file')
        fixed(root/f,digest)
        want.remove(f)
    need(not want,'file list')
def minimum(seconds):
    return (400*10**12*seconds+UNIT-1)//UNIT
def rate(n,seconds):
    return n*UNIT//seconds  # hashes/second, floor
def proof(table):
    need(type(table) is dict and set(table)=={'rows','seconds','columns','difficulty'} and
         table['seconds']==STEP and table['columns']==FIELDS and table['difficulty']==2097152,'schema')
    rows=table['rows']
    need(type(rows) is list and len(rows)==8 and all(type(r) is list and len(r)==4 and
         all(type(x) is int and 0<=x<=10**6 for x in r) for r in rows),'bins')
    def counts(group):return [sum(q) for q in zip(*group)]
    d=[counts(rows[:4]),counts(rows[4:]),counts(rows)]
    # For a 24h window beginning inside a six-hour bin, at most five
    # consecutive bins cover the entire interval, including boundary ties.
    covers=[counts(rows[j:j+5]) for j in range(4)]
    upper=max(x[0] for x in covers)
    generous=max(sum(x[:3]) for x in covers)
    return dict(days=d,hash_s=[rate(v[0],n) for v,n in zip(d,[DAY,DAY,2*DAY])],
          need_day=minimum(DAY),need_48h=minimum(2*DAY),covers=covers,
          bound=upper,inclusive=generous,inclusive_hash_s=rate(generous,DAY),excluded=generous<minimum(DAY))
def reconstruct(records):
    # Optional private input is the numerical series in the accompanying
    # local replay bundle. Only relative six-hour counts enter the release.
    t0=records[0]['reports'][0][0];end=t0+DAY*2
    need(records[-1]['reports'][-1][0]>=end and all(a['z']<b['a'] for a,b in zip(records,records[1:])),'coverage')
    all_events=[(t,k) for r in records for t,k in r['events'] if t0<t<=end]
    need(all(k in FIELDS for t,k in all_events) and all(x[0]<=y[0] for x,y in zip(all_events,all_events[1:])),'events')
    buf=[[0]*4 for _ in range(8)]
    for t,k in all_events:buf[(t-t0-1)//STEP][FIELDS.index(k)]+=1
    receipts=[t for t,k in all_events if k=='accepted']
    peak=max(bisect_right(receipts,t+DAY)-bisect_right(receipts,t) for t in range(t0,t0+DAY+1))
    return dict(columns=FIELDS,seconds=STEP,difficulty=2097152,rows=buf),peak
def quant(q,p):
    # Input is twice the error in ns. Output is 200 times the linearly
    # interpolated quantile, in ns, to permit exact integer comparison.
    need(0<=p<=100 and len(q)>0,'percentile')
    k,f=divmod((len(q)-1)*p,100)
    return (100-f)*q[k]+f*q[min(k+1,len(q)-1)]
def stats(data):
    q=sorted(e for row in data for e in row)
    miss=Counter(sum(e>2000 for e in row) for row in data)
    return dict(n=len(q),hit=bisect_right(q,2000),quantiles=[quant(q,p) for p in [50,95,99]],
          group_misses=[miss[j] for j in range(5)])
def err(x,y,d):
    return abs(x+min(x,max(0,d))-2*y)
def oracle(x,y):
    return max(0,x-2*y,2*y-2*x)
def group(g,matching):
    errors={k:[] for k in ('latest','paired','prior','oracle')}
    bins=Counter()
    for j,v in enumerate(g[4:]):
        w=g[matching[j]];x=v[126]-v[125];y=v[127]-v[126]
        need(x>0 and y>0,'stages')
        errors['latest'].append(err(x,y,max(q[128] for q in g[:4])-v[126]))
        chosen=err(x,y,w[128]-v[126]);errors['paired'].append(chosen)
        need(w[126]<=v[126],'later information')
        errors['prior'].append(err(x,y,w[126]+2*x-v[126]))
        ideal=oracle(x,y);errors['oracle'].append(ideal)
        need(ideal<=min(t[-1] for t in errors.values()),'lower envelope')
        timing=0 if w[128]<=v[126] else 1 if w[128]<v[127] else 2
        bins['timing'+str(timing)]+=1
        bins['upper']+=int(y>x+1000);bins['lower']+=int(2*y+2000<x)
        # Only use long/short information retrospectively to describe
        # failures. The target span cannot be used for early predictions.
        category=str(2*int(x>=150000)+int(y>=150000))
        for label,value in [('n',1),('fail',chosen>2000),('outside',ideal>2000)]:
            bins[category+label]+=int(value)
    return errors,bins
def evaluate(grid,matching):
    bins=Counter();errors={}
    for g in grid:
        z,w=group(g,matching)
        for k,t in z.items():errors.setdefault(k,[]).append(t)
        bins.update(w)
    info={k:stats(v) for k,v in errors.items()}
    need(bins['upper']+bins['lower']==info['oracle']['n']-info['oracle']['hit'],'outside')
    return dict(per_method=info,timing=[bins['timing'+str(i)] for i in range(3)],
                impossible=[bins['upper'],bins['lower']],
                by_duration=[[bins[str(i)+k] for k in ('n','fail','outside')] for i in range(4)])
def rank(grid):
    # Rank only on the number of estimates within 1 us.
    counts=[]
    for key in permutations(range(4)):
        success=0
        for g in grid:
            for j,v in enumerate(g[4:]):
                x=v[126]-v[125];y=v[127]-v[126]
                success+=err(x,y,g[key[j]][128]-v[126])<=2000
        counts.append([success,list(key)])
    return sorted(counts,key=lambda x:(-x[0],x[1]))
def run():
    m.manifest()
    p=root.parent/'r53/effects.json.gz'
    fixed(p,'099a7fdfc2133494f890fd5882d41830e1c5a131651bbc5afe360909333fdbe3')
    previous=m.load(p)['summary']['fp4']['transition']['all']
    doc,ix=m.open_run()
    runs=[];samples=[];counts={}
    for i,r,g in m.expand(doc['runs'],ix):
        if r['kind']!='fp4' or r['phase']!='observed' or r['requested']==1:continue
        n=r['requested'];mapping=[1,2,3,0] if n==2 else [0,1,2,3]
        ranking=rank(g)
        need(ranking[0][1]==mapping and ranking[0][0]>ranking[1][0],'unique top')
        raw=evaluate(g,mapping)
        need(raw['per_method']['paired']['hit']==ranking[0][0],'hit agreement')
        counts[n]=counts.get(n,0)+1
        runs.append(dict(run=i,blocks=n,ranking=ranking,checks=raw))
        # Keep the group order and reorder only the first four positions.
        samples.extend([[row[j] for j in mapping]+row[4:] for row in g])
    need(counts=={2:2,4:2,8:2},'cases')
    fit=evaluate(samples,list(range(4)))
    last=fit['per_method']['latest']
    need((last['n'],last['hit'],last['quantiles'][0])==(previous[0],previous[1][2][1],previous[1][2][0]*25),'R53 reference')
    return dict(prl=proof(json.loads((root/'six_hours.json').read_bytes())),timing=fit,runs=runs)
if __name__=='__main__':
    need(len(sys.argv)<=2,'usage: reconcile.py [local series.json]')
    verify_files()
    out=run()
    need(m.compact(out)==m.compact(m.load(root/'analysis.json.gz')),'replay')
    result=dict(prl=out['prl'],timing=out['timing'])
    if len(sys.argv)==2:
        table,peak=reconstruct(json.loads(Path(sys.argv[1]).read_bytes()))
        need(table==json.loads((root/'six_hours.json').read_bytes()) and peak<=result['prl']['bound'],'local series')
        result['local']={'maximum_accepted':peak,'windows':DAY+1}
    print(json.dumps(result))
