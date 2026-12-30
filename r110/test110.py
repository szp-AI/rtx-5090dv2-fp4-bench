"""Synthetic counterexamples and a tiny exhaustive unit-to-bin assignment oracle."""
from pathlib import Path
from itertools import combinations,combinations_with_replacement,product
from functools import lru_cache
from copy import deepcopy
import base64,zlib,struct,gzip,sys,random
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit110 as m,solve110 as solver,test108 as t,test103
from audit110 import need,digest,enc,rec,span,shifts
def brute(parts,edges,values,u):
    # Independently enumerate all integral placements, with no shift bounds supplied.
    # For each placement the open interval is the intersection of link intervals.
    bins=tuple(i for i,x in enumerate(values) for _ in range(x))
    lo=min(edges)-max(e for s,e in parts);hi=max(edges)-min(s for s,e in parts)
    jobs=[v for v in parts for _ in range(u)]
    @lru_cache(None)
    def reach(v):
        i=len(v)
        if not i:return {(lo,hi)}
        a,b=jobs[i-1];out=set()
        for k,j in enumerate(v):
            if k and j==v[k-1]:continue
            l=edges[j]-b;r=edges[j+1]-a
            for x,y in reach(v[:k]+v[k+1:]):
                if max(x,l)<min(y,r):out.add((max(x,l),min(y,r)))
        return out
    all_windows=sorted(reach(bins));merged=[]
    for l,h in all_windows:
        if merged and merged[-1][1]>l:merged[-1][1]=max(h,merged[-1][1])
        else:merged.append([l,h])
    return merged
def examples():
    tests=[]
    for n in [1,2,3]:
        for u in [1,2]:
            for jobs in combinations_with_replacement(list(combinations(range(4),2)),n):
                for occupied in combinations_with_replacement(range(3),n*u):
                    tests.append((jobs,list(range(4)),[occupied.count(j) for j in range(3)],u))
    seed=random.Random(110)
    for _ in range(768):
        n=seed.randint(1,4);u=seed.randint(1,2);k=seed.randint(1,6)
        js=[tuple(sorted(seed.sample(range(-9,10),2))) for j in range(n)]
        edges=sorted(seed.sample(range(-8,12),k+1));occ=[seed.randrange(k) for i in range(n*u)]
        tests.append((js,edges,[occ.count(j) for j in range(k)],u))
    for jobs,v,expected in (
        ([(0,3),(1,2)],[1,1,0],[[-2,1]]),
        ([(0,3),(1,2)],[1,0,1],[[-1,0],[0,1]]),
        ([(0,3),(1,2)],[1,0,0,1],[]),
        ([(0,4),(1,2)],[1,0,0,1],[[-1,0]]),
        ([(0,5),(2,3)],[1,0,0,1,0],[[-2,-1],[0,1]])):
        ed=list(range(len(v)+1))
        need(brute(jobs,ed,v,1)==expected,'example')
        if v==[1,1,0]:need(solver.match102.fit(jobs,ed,v,1)['allocation'] is None,'quantifier')
        tests.append((jobs,ed,v,1))
    checked=[]
    for js,edges,v,u in tests:
        got=shifts(js,edges,v,u)
        need(got['open_ns']==brute(js,edges,v,u),'brute force')
        checked.append([js,edges,v,u,got])
    return checked
def alter(record,kind):
    q=deepcopy(record)
    roles,x=rec.decode(q,2);r=[list(v) for v in x]
    if 'late' in kind:
        for i in range(2040):r[i][1]=640000
    if 'entry' in kind or kind=='edge':
        add=64 if kind=='edge' else 96
        for k in (0,1):r[2041][k]+=add
    if 'exit' in kind:
        for k in (2,3):r[1][k]+=96
    raw=b''.join(struct.pack('<8I',*v) for v in r)
    b=roles+b''.join(raw[i::32] for i in range(32))
    q.update(sha=digest(b),data=base64.b64encode(zlib.compress(b)).decode('ascii'))
    return q
def run(pipe):
    sample=examples()
    d,_=t.make()
    fixtures={}
    for tag,n,kinds in [('b2',768,['normal','edge','entry','exit','late','late_entry']),
                         ('t2',768,['normal','entry','late']),('t2',804,['normal','exit','late'])]:
        chosen=[q['ordinal'] for q in d['profiles'] if q['tag']==tag and len(q['grid'])==n+2]
        for order,kind in zip(chosen[:len(kinds)],kinds,strict=True):
            r=d['rows'][order]
            r['markers']=alter(r['markers'],kind)
            fixtures[order]=kind
    prior=span.base.check(d)
    raw=gzip.compress(enc(dict(d,fixture=True)),compresslevel=2,mtime=0)
    prior['sha256']=digest(raw)
    revised=span.screened(d,prior)
    result=m.process(raw,d,prior,revised)
    need([result[k] for k in ('preserved_events','permitted_pm','robust')]==[296,90,88],'retained')
    seen=set()
    for v in result['checks']:
        k=v['ordinal']
        if k not in fixtures:continue
        seen.add(k)
        kind=fixtures[k];t0=v['shifts']
        need(v['prior'] and t0['outer']['open_ns']==[[0,320000]],'old acceptance')
        expected=[] if 'late' in kind else [[32,319968]]
        need(t0['inner']['open_ns']==expected,'inner')
        flag=('entry' in kind or 'exit' in kind) if v['tag']=='b2' else None
        need(v['reversal'] is flag and v['joint_eligible']==(bool(expected) and not flag),'decision')
        if kind=='edge':need(v['margins'][0]['min_ns']==-32,'boundary')
        if 'entry' in kind:need(v['margins'][0]['min_ns']==-64,'entry')
        if 'exit' in kind:need(v['margins'][1]['min_ns']==-64,'exit')
    need(seen==set(fixtures) and len(seen)==12,'fixture panel')
    need([result['by_tag'][k]['joint_eligible'] for k in ['b2','t2']]==[20,22],'admission')
    if pipe:
        print(enc(dict(fixture=True,source=base64.b64encode(raw).decode(),legacy=prior,revised=revised,
            result=result,small=sample)).decode())
        return
    try:m.verify(raw)
    except ValueError:pass
    else:raise RuntimeError('accepted fixture as device')
    print('Exhaustive assignments for',len(sample),'tiny instances, special profiles',len(seen))
    print('Synthetic only',result['by_tag'])
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--pipe']),'mode')
    run(bool(sys.argv[1:]))
