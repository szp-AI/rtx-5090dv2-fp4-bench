"""Work-group dispersion, two halves of each group, and conditional service models on historical data."""
from pathlib import Path
from bisect import bisect_right
from itertools import chain
from statistics import median
from collections import Counter
from fractions import Fraction
import sys,json,hashlib
root=Path(__file__).resolve().parent
old=root.parent/'r46'
def need(x,why):
    if not x:raise ValueError(why)
def pin(path,h):
    need(not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest()==h,'fingerprint '+path.name)
pin(old/'markers.py','a77722b639ca4bcbcf3b5fb58ba436973a3f89659f3fa9e71549450d889e4b7d')
sys.path.insert(0,str(old))
import markers as m
G=170
CUT=400000
METRICS=('start','median','first4','last4','max_end','max_span','extent','front_end','back_end')
def manifest():
    wanted={'LICENSE','.gitattributes','README.md','tails.py','test_tails.py','recount.cjs','tails.json.gz'}
    for line in (root/'SHA256SUMS').read_text('ascii').splitlines():
        h,f=line.split('  ')
        need(f in wanted,'manifest')
        pin(root/f,h);wanted.remove(f)
    need(not wanted,'file list')
def med(x):
    need(len(x) in (4,8),'median length')
    n=len(x)//2
    a=sorted(x)
    return a[n-1]+a[n]
def p95(q):
    # All differences are twice ns. The type-7 empirical P95 times 40
    # gives an exact integer even for small samples or ties.
    a=sorted(q)
    i,r=divmod((len(a)-1)*19,20)
    return 20*a[i]+(a[min(i+1,len(a)-1)]-a[i])*r
def stats(q):
    need(q and min(q)>=0,'differences')
    return [sum(q),p95(q),sum(t>2*CUT for t in q),max(q)]
def describe(g):
    s=[x[0] for x in g];t=[x[-1] for x in g]
    need(len(s)==8 and max(s)<min(t),'overlap')
    d=[b-a for a,b in zip(s,t)]
    fields=(med(s),med(d),med(d[:4]),med(d[4:]),2*max(t),2*max(d),
            2*(max(t)-min(s)),2*max(t[:4]),2*max(t[4:]))
    return fields,(max(s)-min(s),max(t)-min(t),min(d[4:])-max(d[:4]),min(t[4:])-max(t[:4]))
def compare(p,q):
    # Positive means the start-selected matching has the smaller statistic.
    return [int(v>u)-int(v<u) for u,v in zip(stats(p),stats(q))]
def controls(grid,previous):
    sample=[describe(g) for g in grid]
    edges=[[abs(a-b) for a,b in zip(own[0],adj[0])]
        for own,adj in zip(sample,sample[1:]+sample[:1])]
    u=sum(x[0] for x in edges[::2]);v=sum(x[0] for x in edges[1::2])
    need(u!=v and [u,v]==previous['start']['d'][0][:2],'start')
    chosen=int(u>v)
    need(chosen==previous['chosen'][0],'choice')
    pairs={}
    for j,k in enumerate(METRICS):
        pairs[k]=[[x[j] for x in edges[o::2]] for o in (chosen,1-chosen)]
    need(all(len(q)==85 for pair in pairs.values() for q in pair),'matching')
    need(sum(map(sum,pairs['median']))==sum(previous['span']['d'][0][:2]),'median')
    return pairs,[p[1] for p in sample]
def spread(rows):
    start,end,elapsed,terminal=zip(*rows)
    return dict(groups=len(rows),max_start=max(start),max_end=max(end),end_above=sum(q>CUT for q in end),
        elapsed=[min(elapsed),med_large(elapsed),max(elapsed),sum(q>0 for q in elapsed),sum(q>CUT for q in elapsed)],
        terminal=[min(terminal),med_large(terminal),max(terminal),sum(q>0 for q in terminal),sum(q>CUT for q in terminal)])
def med_large(q):
    return int(2*median(q))
def pool_pairs(tables):
    result={}
    for k in METRICS:
        a=[x[k][0] for x in tables]
        b=[x[k][1] for x in tables]
        left=sorted(chain.from_iterable(a));right=sorted(chain.from_iterable(b))
        wins=[compare(x,y) for x,y in zip(a,b)]
        tail=[stats(x)[2]-stats(y)[2] for x,y in zip(a,b)]
        omitted=[sum(tail)-v for v in tail]
        result[k]=dict(values=[stats(left),stats(right)],n=len(left),
            comparisons=[[v.count(1),v.count(0),v.count(-1)] for v in zip(*wins)],
            ranks=[sum(x<y for x,y in zip(left,right)),sum(x>y for x,y in zip(left,right))],
            omit_tail=[min(omitted),max(omitted)])
    return result
def crossing(g):
    # Each of the four late warps has two cut coordinates, indexed by
    # the earliest and latest terminal marker of the first four.
    front=g[:4];late=g[4:]
    a=min(v[-1] for v in front);b=max(v[-1] for v in front)
    s=min(v[0] for v in g);s1=max(v[0] for v in late);c=max(v[-1] for v in late)
    need(s<=s1<a<=b<min(v[-1] for v in late)<=c,'order')
    early=[bisect_right(v,a)-1 for v in late]
    late_counts=[bisect_right(v,b)-1 for v in late]
    need(all(0<=x<=y<128 for x,y in zip(early,late_counts)),'markers')
    # Charge a full unfinished segment per slow warp in the first part;
    # do not credit it in the final part. Units are marker indices only.
    numerator=(512-sum(late_counts)-4)*(a-s1)
    denominator=(sum(early)+4)*(c-b)
    need(numerator>=0 and denominator>0,'bounds')
    return early,late_counts,numerator,denominator,c-s,b-s
def projections(W,series):
    # Freeze the per-group marker rate observed up to last front completion.
    # The two cases use zero or one additional segment per later warp.
    n=len(series)
    need(W>0 and n==G and all(0<row[5]<row[4] for row in series),'projection')
    full=max(v[4] for v in series)
    def estimate(pad):
        q=[Fraction(512+sum(v[1])+pad,1024*v[5]) for v in series]
        return [int(W*10**6*min(q)),sum(int(W*10**6*t/n) for t in q)]
    return dict(reference=W*10**6//full,lower=estimate(0),upper=estimate(4))
def sequence(grid,row):
    info=[crossing(g) for g in grid]
    h=lambda j:sorted([t,n] for t,n in Counter(chain.from_iterable(e[j] for e in info)).items())
    least=min(Fraction(e[2],e[3]) for e in info)
    # Separate final-position effects from timing of all earlier work.
    steps=[]
    for k in range(1,129):
        y=[min(v[k] for v in g[4:])-max(v[k] for v in g[:4]) for g in grid]
        steps.append([min(y),med_large(y),max(y),sum(t>0 for t in y)])
    return dict(first=h(0),last=h(1),ratio_floor_ppm=int(least*10**6),
        groups_above_one=sum(e[2]>e[3] for e in info),strict_throughout=sum(x[3] for x in steps),
        step_cut=[steps[k-1] for k in [1,16,32,64,96,127,128]],trace=m.sha(m.compact(steps)),
        model=projections(row['ops'],info))
def run():
    m.manifest()
    dep=root.parent/'r51/summary.json.gz'
    pin(dep,'38319eaf50e1649a5dbf5218a0d87e1ea598d437ad33706c0a8ade640dba984d')
    old_rows=m.load(dep)['runs']
    doc,index=m.open_run()
    results=[];detail={};spans={}
    for i,row,grid in m.expand(doc['runs'],index):
        if row['phase']=='small':continue
        prev=old_rows[i];w=[grid[(77*j)%G] for j in range(G)]
        need((prev['run'],prev['phase'],prev['kind'],prev['blocks'])==
          (i,row['phase'],row['kind'],row['requested']),'run metadata')
        p,d=controls(w,prev)
        detail[i]=p;spans[i]=d
        r=dict(run=i,phase=row['phase'],kind=row['kind'],blocks=row['requested'],chosen=prev['chosen'][0],
               spread=spread(d),pairs={k:[stats(x),stats(y)] for k,(x,y) in p.items()})
        if r['phase']=='observed' and r['blocks']>1:
            r['progress']=sequence(w,row)
        results.append(r)
    need(len(results)==48,'full inputs')
    summary={}
    for kind in ['int8','fp4']:
        groups={}
        for phase in ('endpoints','observed'):
            for selector in ['all','one','multi']:
                ids=[r['run'] for r in results if r['kind']==kind and (r['phase']=='observed')==(phase=='observed')
                  and (selector=='all' or (r['blocks']==1)==(selector=='one'))]
                need(len(ids)=={'all':8,'one':2,'multi':6}[selector]*(1 if phase=='observed' else 2),'stratum')
                groups[phase+'_'+selector]=dict(runs=ids,dispersion=spread([v for i in ids for v in spans[i]]),
                    metrics=pool_pairs([detail[i] for i in ids]))
        rows=[r['progress'] for r in results if r['kind']==kind and 'progress' in r]
        def combine(k):
            num=Counter()
            for r in rows:num.update(dict(r[k]))
            return sorted([k,v] for k,v in num.items())
        groups['progress']=dict(first=combine('first'),last=combine('last'),
            strict=sum(x['strict_throughout'] for x in rows),ratio_min=min(x['ratio_floor_ppm'] for x in rows),
            faster=sum(x['groups_above_one'] for x in rows),
            equal_peak=max(x['model']['upper'][0] for x in rows),
            flexible_peak=max(x['model']['upper'][1] for x in rows),
            possible=[sum(x['model']['upper'][j]>x['model']['reference'] for x in rows) for j in range(2)])
        summary[kind]=groups
    return dict(runs=results,summary=summary)
if __name__=='__main__':
    manifest()
    result=run()
    need(m.compact(result)==m.compact(m.load(root/'tails.json.gz')),'replay')
    print(json.dumps({k:{name:v[name] for name in ('endpoints_all','endpoints_multi','progress')} for k,v in result['summary'].items()}))
