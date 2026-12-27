"""A clock-local bracket on the duration of target-rate intervals. Offline only."""
from pathlib import Path
from itertools import accumulate
from bisect import bisect_left,bisect_right,insort
import sys,json,gzip,hashlib
base=Path(__file__).resolve().parent
goal=3352000  # logical operations/ns
widths=(500000,1000000,1500000,2000000)
pads=(0,32,1024)
def need(ok,why):
    if not ok:raise ValueError(why)
def locked(path,h):
    raw=path.read_bytes()
    need(not path.is_symlink() and hashlib.sha256(raw).hexdigest()==h,'dependency '+path.name)
    return raw
def original():
    raw=locked(base.parent/'r57/fp4.json.gz','9c57a22cc2833e4156e29742d161eef3ee35165e86dcb235013fcb53ff3dda2b')
    return json.loads(gzip.decompress(raw))
def traces():
    v=original()
    for k in ['count','eligible','issue','pipe']:
        for n,(_,grid) in enumerate(v[k]):
            yield ['block',k,n],8,[list(accumulate(z*32 for z in y)) for y in grid]
    directory=base.parent/'r46'
    locked(directory/'markers.py','a77722b639ca4bcbcf3b5fb58ba436973a3f89659f3fa9e71549450d889e4b7d')
    locked(base.parent/'r38/DV2-Frontier/locality.cu','57672b139c90a024580b6214d34e41446db792615a29c131212bf3ab8cf91f02')
    sys.path.insert(0,str(directory))
    import markers as m
    doc,ix=m.open_run()
    for i,x,g in m.expand(doc['runs'],ix):
        if x['kind']=='fp4' and x['phase']=='observed':
            yield ['warp',i,x['requested']],1,[row for z in g for row in z]
def profile(parts,unit,g=goal,err=0,spans=widths):
    """A segment may carry its entire work anywhere in [start,end].
    Bounds on the true best mean only, without assigning a hardware peak.
    """
    need(type(unit) is type(g) is type(err) is int and unit>0 and g>0 and err>=0,'units')
    need(spans and all(type(x) is int and x>0 for x in spans),'durations')
    need(parts and all(type(s) is type(t) is int and 0<=s<t for s,t in parts),'segment geometry')
    pairs=sorted(((a-err)*g,(b+err)*g) for a,b in parts)
    n=len(pairs)
    starts=[a for a,b in pairs];ends=sorted(b for a,b in pairs)
    wide=[x*g for x in spans];floor=[0]*len(wide);cap=[0]*len(wide)
    retained=[];lower=0;upper=0;lo=None;hi=None
    # A window containing p segments certifies p*unit/g ns. Slide it to
    # the first retained start. Count endings by a+p*unit, removing only
    # skipped starts whose segment has already ended. Use the fixed point
    # from above. Monotonicity ensures no larger feasible p is skipped.
    for i,(a,b) in enumerate(pairs):
        if not i or a!=starts[i-1]:
            p=n-i
            while p>lower:
                z=a+p*unit
                count=bisect_right(ends,z)-i+len(retained)-bisect_right(retained,z)
                if count>=p:
                    need(count==p,'lower fixed point')
                    lower=p;lo=a//g
                    break
                p=count
            for k,dt in enumerate(wide):
                z=a+dt
                count=bisect_right(ends,z)-i+len(retained)-bisect_right(retained,z)
                floor[k]=max(floor[k],count)
        # Only a segment longer than the smallest future query can straddle
        # both boundaries. All earlier starts are otherwise subtracted once.
        if b-a>min(lower*unit,*wide):insort(retained,b)
    # For positive overlap, move the left boundary right up to, but strictly
    # before, the next ending b. Starts exactly at b + duration do not count.
    # Use a supremum for this boundary convention, including endpoint ties.
    for i,b in enumerate(ends):
        if i and b==ends[i-1]:continue
        p=n-i
        while p>upper:
            count=bisect_left(starts,b+p*unit)-i
            if count>=p:
                need(count==p,'upper fixed point')
                upper=p;hi=b//g
                break
            p=count
        for k,dt in enumerate(wide):
            count=bisect_left(starts,b+dt)-i
            cap[k]=max(cap[k],count)
    need(0<=lower<=upper<=n and all(0<=a<=b<=n for a,b in zip(floor,cap)),'order')
    return dict(pad_ns=err,lower_segments=lower,left_ns=lo,upper_segments=upper,
                left_limit_ns=hi,contained=floor,touched=cap)
def run():
    rows=[]
    for case,n,z in traces():
        need(len(z)==1360//n and all(len(v)==129 for v in z),'markers')
        parts=[(x,y) for row in z for x,y in zip(row,row[1:])]
        unit=n*2048*32768
        need(len(parts)*unit==356515840*32768,'work')
        rows.append(dict(case=case,segments=len(parts),unit=unit,results=[profile(parts,unit,goal,p) for p in pads]))
    need(len(rows)==len(set(str(r['case']) for r in rows))==17,'samples')
    return dict(goal=goal,widths=widths,pads=pads,rows=rows)
def checked(write=False):
    v=run()
    dst=base/'analysis.json'
    raw=(json.dumps(v,separators=(',',':'))+'\n').encode()
    if write and not dst.exists():
        with dst.open('xb') as f:f.write(raw)
    need(dst.read_bytes()==raw,'result table')
    return v
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--write']),'usage')
    print(json.dumps(checked(len(sys.argv)==2),separators=(',',':')))
