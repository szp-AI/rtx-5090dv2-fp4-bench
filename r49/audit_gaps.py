"""All-warp marker gaps and first-return dispersion in R46, on the original device time axis."""
from pathlib import Path
from bisect import bisect_left,bisect_right
from collections import Counter
from itertools import chain,pairwise
from math import ceil
import gzip,hashlib,json,statistics,sys
root=Path(__file__).resolve().parent
old=root.parent/'r46'
sys.path.insert(0,str(old))
import markers as m
from markers import need
import audit_grid as core
CUT=150000
def all_gaps(lines,cut):
    need(len(lines)>0 and type(cut) is int and cut>0,'input')
    lo=max(v[0] for v in lines);hi=min(v[-1] for v in lines)
    need(lo<hi and all(all(x<y for x,y in pairwise(v)) for v in lines),'domain')
    # Adjacency in a sorted union. Keep the common-span boundaries.
    unique=sorted(set(chain.from_iterable(lines)))
    common=unique[bisect_left(unique,lo):bisect_right(unique,hi)]
    need(common[0]==lo and common[-1]==hi,'endpoints')
    full=[(a,b) for a,b in pairwise(common) if b-a>=cut]
    other=max((b-a for a,b in pairwise(common) if b-a<cut),default=0)
    # Independent long-interval depth sweep. Keep zero-net-change edges:
    # those may be two adjacent long intervals with a shared marker.
    events=Counter()
    for seq in lines:
        for x,y in pairwise(seq):
            if y-x>=cut and x<hi and lo<y:
                events[max(lo,x)]+=1
                events[min(hi,y)]-=1
    a=lo;n=0;again=[]
    for t,change in sorted(events.items()):
        if n==len(lines) and t-a>=cut:again.append((a,t))
        n+=change
        need(0<=n<=len(lines),'depth')
        a=t
    need(not n and full==again,'union vs all-warp depth')
    return lo,hi,full,other
def returns(lines,start,end,med):
    delays=[]
    for v in lines:
        i=bisect_right(v,start)
        need(0<i<len(v) and v[i]>=end,'interior')
        delays.append(v[i]-end)
    delays.sort()
    need(delays[0]==0,'right marker')
    n=len(delays)
    return dict(left_ns=start,right_ns=end,width_ns=end-start,within_median=bisect_right(delays,med),
                median_ns=statistics.median(delays),p95_ns=delays[ceil(n*.95)-1],
                p99_ns=delays[ceil(n*.99)-1],max_ns=delays[-1])
def erase(grid,gaps):
    # Counterfactual only. Map the end and beginning of each gap to one
    # instant. No warp here has consecutive endpoints exactly on both sides.
    def t(x):return x-sum(b-a for a,b in gaps if b<=x)
    result=[[[t(x) for x in v] for v in g] for g in grid]
    removed=sum(b-a for a,b in gaps)
    for original,new in zip(grid,result):
        for v,w in zip(original,new):
            need(all(y>x for x,y in pairwise(w)) and (v[-1]-v[0])-(w[-1]-w[0])==removed,'compression')
    return result
def inspect(i,r,grid,base):
    need(r['phase']=='observed' and i==base['run'] and r['requested']==base['blocks']
          and r['seed']==base['seed'] and r['kind']==base['kind'],'placement')
    lines=list(chain.from_iterable(grid))
    need(len(lines)==1360,'count')
    lo,hi,gaps,small=all_gaps(lines,CUT)
    med=base['median_ns']
    need(hi-lo==base['span_ns'] and base['cut_ns']==CUT and med==statistics.median(y-x for v in lines
          for x,y in pairwise(v)),'original')
    drop=sum(b-a for a,b in gaps)
    detail=[returns(lines,a,b,med) for a,b in gaps]
    dense=erase(grid,gaps)
    shifted=statistics.median(y-x for s in dense for v in s for x,y in pairwise(v))
    need(shifted==int(shifted) and max(shifted,med)*3<=CUT,'threshold')
    identity=core.compare(grid,CUT,med)
    need(all(identity[k]==base[k] for k in identity),'R46 original')
    if gaps:
        compact=core.compare(dense,CUT,med)
        revised=compact if shifted==med else core.compare(dense,CUT,int(shifted))
    else:compact=revised=identity
    need(revised['anchors']<=base['anchors'],'monotonic length')
    witnesses=[]
    for group,anchor,t,j,u,x,y,c,d,center in base['deep']:
        if not center:continue
        need(grid[group][anchor][t:t+2]==[x,y] and grid[group][j][u:u+2]==[c,d] and
             anchor!=j and (d-c)*2<=3*med and 4*min(c-x,y-d)>=y-x,'witness')
        associated=[(a,b) for a,b in gaps if x<=a and b<=y]
        need(len(associated)==1,'one global gap per original central anchor')
        a,b=associated[0]
        need(u>0 and b<=c<d<=y and grid[group][j][u-1]<=a,'after return')
        p,q=dense[group][anchor][t:t+2]
        u0,u1=dense[group][j][u:u+2]
        witnesses.append(dict(group=group,anchor=anchor,step=t,peer=j,slot=u,
              gap_left_ns=a,anchor_after_ns=y-b,peer_after_ns=c-b,
              peer_duration_ns=d-c,remaining_ns=q-p,still_long=q-p>=CUT,
              still_central=4*min(u0-p,q-u1)>=q-p))
    need(len(witnesses)==base['central_pairs'],'witness count')
    crossed=0
    untouched=Counter(anchors=0,any=0,central=0,margin=0,two=0)
    for seq in grid:
        for j,v in enumerate(seq):
            for x,y in pairwise(v):
                if y-x<CUT:continue
                if any(x<=a and b<=y for a,b in gaps):
                    crossed+=1
                    continue
                anyhit,two,center,one,*_=core.interior(seq,j,x,y,med)
                untouched.update(dict(anchors=1,any=anyhit,central=center,margin=one,two=two))
    need(crossed<=1360*len(gaps) and crossed<=identity['anchors'],'crossed')
    need(untouched['anchors']+crossed==identity['anchors'] and untouched['anchors']<=compact['anchors'],'partition')
    def counts(z):
        all_hits=[h for h in z['deep'] if h[-1]]
        affected=sum(any(grid[f[0]][f[3]][f[4]]<=a and b<=grid[f[0]][f[3]][f[4]+1]
                         for a,b in gaps) for f in all_hits)
        return dict(anchors=z['anchors'],any=z['ungated']['any'],two=z['ungated']['two_same_peer'],
             central=z['ungated']['central'],margin=z['ungated']['margin'],pairs=z['central_pairs'],
             new_peer_crosses_gap=affected,own=z['own']['central'],matched=z['matched'],other=z['other']['central'])
    num=r['ops'];wall=r['wall_ns']
    need(0<hi-lo<=wall and 0<=drop<hi-lo,'time')
    return dict(run=i,kind=r['kind'],blocks=r['requested'],first_ns=lo,last_ns=hi,
          duration_ns=hi-lo,median_ns=med,shifted_median_ns=int(shifted),gaps=detail,
          other_max_ns=small,total_ns=drop,spanning_anchors=crossed,witnesses=witnesses,
          before=counts(identity),untouched=untouched,fixed=counts(compact),updated=counts(revised),
          wall_ns=wall,ops=num,measured_tops=num/(1000*wall),without_tops=num/(1000*(wall-drop)),
          pooled_without_tops=core.pool(num,[v[-1]-v[0] for q in dense for v in q]))
def total(rows):
    need(len(rows)==8 and Counter(x['blocks'] for x in rows)=={1:2,2:2,4:2,8:2},'groups')
    gaps=[g['width_ns'] for r in rows for g in r['gaps']]
    witnesses=[(r['run'],w) for r in rows for w in r['witnesses']]
    nt=sum(x['duration_ns'] for x in rows)
    ops=sum(x['ops'] for x in rows)
    wall=sum(x['wall_ns'] for x in rows)
    unique=lambda *keys:len({(run,*(v[k] for k in keys)) for run,v in witnesses})
    delay=[w['peer_after_ns'] for i,w in witnesses]
    answer=dict(events=len(gaps),runs=sum(bool(r['gaps']) for r in rows),
        gap_ns=sum(gaps),common_ns=nt,minimum_ns=min(gaps),maximum_ns=max(gaps),
        max_smaller_ns=max(r['other_max_ns'] for r in rows),fraction=sum(gaps)/nt,
        crossed=sum(r['spanning_anchors'] for r in rows),anchor_hits=unique('group','anchor','step'),
        unique_steps=unique('group','peer','slot'),groups=unique('group'),pairs=len(witnesses),
        linked=unique('gap_left_ns'),min_return=min(delay,default=None),max_return=max(delay,default=None),
        retained_pairs=sum(z['still_long'] and z['still_central'] for _,z in witnesses),
        wall_tops=ops/(1000*wall),without_tops=ops/(1000*(wall-sum(gaps))),
        pooled_peak=max(r['pooled_without_tops'] for r in rows),without_peak=max(r['without_tops'] for r in rows))
    for k in ('before','untouched','fixed','updated'):
        answer[k]={f:sum(r[k][f] for r in rows) for f in rows[0][k]}
    return answer
def run():
    m.manifest()
    m.checked_source(old/'analysis.json.gz','cc885b452fe0bf82861cd1bcd9e2208dfe564d33c2fb96f531041f551357d414')
    m.checked_source(old/'audit_grid.py','e77c36b3cc6faeda77cd98be2b39e733ae4d28cc254987dd40c971752130c9c9')
    m.checked_source(old/'markers.py','a77722b639ca4bcbcf3b5fb58ba436973a3f89659f3fa9e71549450d889e4b7d')
    p=m.load(old/'analysis.json.gz')
    old_rows={r['run']:r for r in p['records']}
    doc,index=m.open_run()
    records=[inspect(i,r,g,old_rows[i]) for i,r,g in m.expand(doc['runs'],index) if r['phase']=='observed']
    need(len(records)==16,'observed')
    return dict(records=records,summary={label:total([d for d in records if d['kind']==label])
        for label in ('int8','fp4')})
def manifest():
    expected={'.gitattributes','LICENSE','README.md','audit_gaps.py','test_gaps.py','recheck.cjs','gaps.json.gz'}
    seen=set()
    for line in (root/'SHA256SUMS').read_text('ascii').splitlines():
        h,f=line.split('  ')
        need(f in expected and f not in seen,'file')
        m.checked_source(root/f,h)
        seen.add(f)
    need(seen==expected,'manifest')
if __name__=='__main__':
    manifest()
    d=run()
    need(m.compact(d)==m.compact(m.load(root/'gaps.json.gz')),'replay')
    print(json.dumps(d['summary'],indent=2))
