"""Independent marker replay. No GPU access. Public outputs omit topology and absolute clocks."""
from pathlib import Path
from bisect import bisect_left,bisect_right
from collections import defaultdict,Counter
import gzip,json,statistics,sys,hashlib,math
base=Path(__file__).resolve().parent
def need(v,why):
    if not v:raise ValueError(why)
def load(path):return json.loads(gzip.decompress(path.read_bytes()))
def entries(row):
    split=row['requested']
    width=8//split
    need(row['nt']==width*32 and row['grid']==170*split,'blocks')
    need(row['placement']==dict(moved=0,sms=170,coincident=170,eligible=True),'placement')
    t=row['markers_ns'];ids=row['ids']
    need(len(t)==len(ids)==1360 and len(set(ids))==170 and all(n==8 for n in Counter(ids).values()),'warps')
    grouped=defaultdict(list)
    for j in range(0,len(t),width):
        need(len(set(ids[j:j+width]))==1,'mixed block')
        grouped[ids[j]].extend(t[j:j+width])
    groups=[grouped[z] for z in sorted(grouped)]
    for seq in groups:
        need(len(seq)==8 and max(a[0] for a in seq)<min(a[-1] for a in seq),'co-residency')
        for v in seq:
            need(len(v)==(129 if row['phase']=='observed' else 2)
                and all(type(x) is int and x>=0 for x in v)
                and all(x<y for x,y in zip(v,v[1:])),'time order')
    return groups
def inside(v,left,right,med,cut):
    # Only complete segments. A start before the anchor or completion past its
    # right endpoint does not count. Return positions relative to the anchor.
    start=bisect_left(v,left);end=bisect_right(v,right)-1
    hits=[[v[j]-left,v[j+1]-v[j],right-v[j+1]] for j in range(start,end)
        if 2*(v[j+1]-v[j])<=3*med]
    coverage=0
    for j in range(max(0,start-1),min(len(v)-1,end+1)):
        if v[j+1]-v[j]>=cut:coverage+=max(0,min(right,v[j+1])-max(left,v[j]))
    return hits,coverage
def measures(row,data):
    p=row['requested'];w=8//p
    dt=[y-x for seq in data for v in seq for x,y in zip(v,v[1:])]
    med=statistics.median(dt)
    need(int(med)==med,'median')
    med=int(med);cut=max(150000,3*med)
    names=['different_sm']+(['within_cta'] if p<8 else [])+(['other_cta_same_sm'] if p>1 else [])
    counts={name:Counter() for name in names}
    n=valid=0;durations=[]
    witnesses=[];distances=[]
    all_peers=Counter()
    for g,seq in enumerate(data):
        for j,v in enumerate(seq):
            peers=[data[(g+53)%170][j]]
            if p<8:peers.append(seq[j^1])
            if p>1:peers.append(seq[j^w])
            for left,right in zip(v,v[1:]):
                if right-left<cut:continue
                n+=1
                if any(q[0]>left or q[-1]<right for q in peers):continue
                valid+=1;d=right-left
                durations.append(d)
                for name,q in zip(names,peers):
                    a=counts[name]
                    hits,covered=inside(q,left,right,med,cut)
                    a['at_least_one']+=int(bool(hits));a['at_least_two']+=int(len(hits)>1)
                    a['completed']+=len(hits)
                    a['same_long_ns']+=covered
                    a['middle']+=any(min(x,z)*4>=d for x,y,z in hits)
                    a['margin_half']+=any(2*min(x,z)>=med for x,y,z in hits)
                    a['margin_one']+=any(min(x,z)>=med for x,y,z in hits)
                    a['margin_two']+=any(min(x,z)>=2*med for x,y,z in hits)
                    if name=='other_cta_same_sm':
                        if hits:witnesses.append([d,covered,hits])
                        distances.extend(min(x,z) for x,y,z in hits)
                if p==2:
                    # A separate sensitivity check uses all four warps in
                    # the other block after applying a common coverage gate.
                    other=seq[4:] if j<4 else seq[:4]
                    if any(q[0]>left or q[-1]<right for q in other):continue
                    lists=[inside(q,left,right,med,cut)[0] for q in other]
                    all_peers['n']+=1
                    all_peers['any']+=any(lists)
                    all_peers['all']+=all(lists)
                    all_peers['any_two']+=any(len(r)>=2 for r in lists)
                    all_peers['any_middle']+=any(4*min(x,z)>=d for r in lists for x,y,z in r)
                    all_peers['any_margin_one']+=any(min(x,z)>=med for r in lists for x,y,z in r)
                    all_peers['any_margin_half']+=any(2*min(x,z)>=med for r in lists for x,y,z in r)
    old=row['overlap']
    need([med,n,valid]==[old['median_ns'],old['all_anchors'],old['comparable']],'anchor counts')
    for name,z in counts.items():
        for k in ('at_least_one','at_least_two','completed'):need(z[k]==old[name][k],'count '+name)
        need(z['same_long_ns']<=sum(durations),'intersections')
    return dict(kind=row['kind'],seed=row['seed'],blocks=p,median_ns=med,cut_ns=cut,
        anchors=n,valid=valid,total_duration_ns=sum(durations),counts=counts,all_peers=all_peers,
        witnesses=sorted(witnesses),max_margin=max(distances,default=None))
def replay(doc):
    need(doc['complete'] and len(doc['runs'])==64,'collection')
    outputs=[];controls={}
    for r in doc['runs']:
        g=entries(r)
        if r['phase']=='small':continue
        key=(r['kind'],r['seed'],r['requested'])
        x=controls.setdefault(key,dict(kind=key[0],seed=key[1],blocks=key[2],ops=r['ops'],gold=r['output']))
        need(x['gold']==r['output'] and x['ops']==r['ops'] and r['phase'] not in x,'output or phase')
        x[r['phase']]=r['wall_ns']
        if r['phase']=='observed':outputs.append(measures(r,g))
    need(len(outputs)==len(controls)==16 and all({'forward','reverse','observed'}<=set(x) for x in controls.values()),'design')
    return dict(detail=outputs,controls=list(controls.values()))
if __name__=='__main__':
    data=replay(load(Path(sys.argv[1])))
    out=Path(sys.argv[2])
    with out.open('xb') as f:
        f.write(gzip.compress(json.dumps(data,separators=(',',':'),allow_nan=False).encode(),mtime=0))
    need(load(out)==data,'roundtrip')
    for r in data['detail']:
        if r['blocks']==2:print(r['kind'],r['seed'],r['valid'],r['max_margin'],r['counts']['other_cta_same_sm'],r['all_peers'])
