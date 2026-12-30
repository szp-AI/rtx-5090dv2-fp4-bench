"""Necessary duration checks and sharp relocation bounds for zero-Tensor bins."""
from pathlib import Path
from hashlib import sha256
from itertools import accumulate
from collections import Counter
import sys,json,gzip
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r103').is_dir() else HERE.parent/'release'
R103='3b181551c89442ae626978392a3c231d878f7ca546f8771e0824d1c5dee49d05'
def need(v,s):
    if not v:raise ValueError(s)
def sha(b):return sha256(b).hexdigest()
def enc(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def seal(n,h):
    d=ROOT/('r'+str(n));raw=(d/'SHA256SUMS').read_bytes()
    need(sha(raw)==h,'index')
    for line in raw.decode('ascii').splitlines():
        sig,name=line.split('  ')
        f=d/name
        need(name==Path(name).name and f.is_file() and not f.is_symlink() and sha(f.read_bytes())==sig,'source')
seal(103,R103)
sys.path[:0]=[str(HERE),str(ROOT/'r103')]
import plan103 as p,align103 as old,audit103 as base
def band(lo,reference):
    need(type(lo) is int and lo>=0 and type(reference) is int and reference>0,'reference')
    if lo<=reference:return 'inside'
    return 'edge' if 999*lo<=1000*reference+2000000 else 'conflict'
def minimum(steps,work):
    need(len(steps)==len(work)>0 and all(type(x) is int and x>0 for x in steps)
        and all(type(x) is int and x>=0 for x in work),'bins')
    hit=[j for j,x in enumerate(work) if x]
    need(hit,'missing work')
    first=hit[0];last=hit[-1]
    core=sum(steps[first+1:last])
    cover=sum(steps[first:last+1])
    empty=[j for j in range(first+1,last) if not work[j]]
    return dict(positive=[first,last],required_ns=core,outer_ns=cover,
        interior_zero_bins=len(empty),interior_zero_ns=sum(steps[j] for j in empty))
def label(low,high):
    need(low<=high,'time interval')
    return 'early_less' if high<0 else 'late_less' if low>0 else 'overlap'
def moves(gap,gains):
    # Strict positivity after relocation is required, including when gap == 0.
    if gap<0:return 0
    for i,v in enumerate(sorted(gains,reverse=True),1):
        gap-=v
        if gap<0:return i
    return None
def sensitivity(steps,work,pairs):
    (a,b),(c,d)=pairs
    need(0<=a<b<c<d<len(steps) and all(work[j]>0 for j in (a,b,c,d)),'crossings')
    first,last=minimum(steps,work)['positive']
    # Interior zeros stay between the same positive endpoints. The first and
    # last selected portions are disjoint. All other positions have weight zero.
    pool=[]
    for i in range(first+1,last):
        if not work[i]:pool.append((steps[i],1 if a<i<b else -1 if c<i<d else 0))
    mass=sum(t for t,k in pool)
    offset=sum(t*k for t,k in pool)
    lower=sum(steps[a+1:b])-sum(steps[c:d+1])
    upper=sum(steps[a:b+1])-sum(steps[c+1:d])
    left=[lower-offset-mass,upper-offset-mass]
    right=[lower-offset+mass,upper-offset+mass]
    robust=label(*left)==label(*right)
    costs=[moves(upper,[t*(1+k) for t,k in pool]),moves(-lower,[t*(1-k) for t,k in pool])]
    need((costs[0] is not None)==(left[1]<0) and (costs[1] is not None)==(right[0]>0),'extrema')
    return dict(crossings=pairs,delta_ns=[lower,upper],direction=label(lower,upper),
        all_late_ns=left,all_early_ns=right,robust=robust,
        min_moves_early_less=costs[0],min_moves_late_less=costs[1])
def assess(q,row,info):
    need(row['event_ns']==q['event_ns']==info['event_ns'] and q['tag']==row['tag']==info['tag'],'association')
    steps=[r[0] for r in q['grid']];work=[int(v[3]) for v in q['grid']]
    z=minimum(steps,work)
    lo=z['required_ns']
    time=band(lo,row['event_ns']);host=band(lo,row['wall_ns'])
    mark=row['markers']
    span=band(lo,mark['span_ns']) if mark is not None else None
    bands=[time,host,span]
    usable=all(v in ('inside',None) for v in bands)
    status='inside' if usable else 'conflict' if 'conflict' in bands else 'edge'
    parts=info['intervals']
    pairs=[v['crossing_bins'] for v in (parts[0],parts[-1])]
    study=sensitivity(steps,work,pairs)
    need(study['direction']==old.compare_ends(info)['time'] and info['internal_empty']==z['interior_zero_bins'],'legacy')
    matched=mark is not None and info['alignment']['allocation'] is not None
    return dict(ordinal=q['ordinal'],tag=q['tag'],bounds=z,event=time,wall=host,marker=span,status=status,
        event_ns=row['event_ns'],pm_usable=usable,marker_usable=usable and matched,
        observed=study if usable else None,stable_sign=study['direction'] if usable and study['robust'] else None)
def totals(entries,rows):
    grouped={}
    for k in p.TAGS:
        selected=[v for v in entries if v['tag']==k]
        need(len(selected)==24,'coverage')
        sides=[[rows[v['ordinal']+s]['event_ns'] for v in selected] for s in (-1,0,1)]
        need(all(t['event_ns']==v for t,v in zip(selected,sides[1],strict=True)),'clock conservation')
        eligible=[v['observed'] for v in selected if v['pm_usable']]
        robust=[v['stable_sign'] for v in selected if v['stable_sign'] is not None]
        grouped[k]=dict(total=24,event_totals_ns=[sum(v) for v in sides],
            pm_slower_than_both=sum(b>max(a,c) for a,b,c in zip(*sides,strict=True)),
            conflicts=sum(v['status']=='conflict' for v in selected),edge=sum(v['status']=='edge' for v in selected),
            admitted=len(eligible),marker_admitted=sum(v['marker_usable'] for v in selected),
            positions_sensitive=len(eligible)-len(robust),withheld_or_sensitive=len(selected)-len(robust),
            admitted_signs=dict(Counter(v['direction'] for v in eligible)),robust_signs=dict(Counter(robust)))
    return grouped
def screened(doc,legacy):
    now=[assess(q,doc['rows'][q['ordinal']],info) for q,info in zip(doc['profiles'],legacy['series'],strict=True)]
    out=totals(now,doc['rows'])
    for k,v in out.items():
        original=legacy['information'][k]
        need(v['event_totals_ns']==original['exposure_ns'] and v['pm_slower_than_both']==original['pm_slower_than_both'],'independent event')
    return dict(parent=R103,source=legacy['sha256'],legacy_digest=legacy['summary_hash'],checks=now,
        preserved_events=len(doc['rows']),timing_usable=legacy['timing_usable'],by_tag=out,
        permitted_pm=sum(v['pm_usable'] for v in now),robust=sum(v['stable_sign'] is not None for v in now),
        throughput=None,causality=False)
def verify(blob):
    legacy=base.audit(blob)
    return screened(json.loads(gzip.decompress(blob)),legacy),legacy
if __name__=='__main__':
    need(len(sys.argv) in (2,3),'capture required')
    out,legacy=verify(Path(sys.argv[1]).read_bytes())
    if len(sys.argv)==3:
        need(sys.argv[2]=='--both','format')
        out=dict(revised=out,legacy=legacy)
    print(enc(out).decode())
