"""Exact bounds for periodic fault coverage in the FP4 host readback plan."""
from pathlib import Path
import sys,math,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tap_phase import *
def ring_gaps(t,period):
    z=sorted(t)
    return [b-a for a,b in zip(z,z[1:]+[z[0]+period])]
def shapes(q,cap,first=False,skip=6,step=1):
    """Normalize one hit of slot 0, even marker to time zero.
    An optimal marker window forces a permutation every q visits. A slot
    with both markers has one hit per marker at distances 6q +/- skip.
    Insert the earlier of each pair in chronological order. The later
    endpoint is then forced up to the two signs of the distance.
    """
    half=q*6;period=2*half;minimum=6 if step==1 else 5
    def visit(last,free,known,seen):
        stop=known[0] if known else period
        remaining=13-len(seen)
        if period-last>cap*remaining or period-last<minimum*remaining or stop<last+minimum:return
        if free==0:
            hits=seen+known;gaps=ring_gaps(hits,period)
            if min(gaps)>=minimum and max(gaps)<=cap:yield tuple(hits)
            return
        if stop-last<=cap and known:yield from visit(stop,free,known[1:],seen+[stop])
        l=max(last+minimum,period-(remaining-1)*cap)
        u=min(last+cap,stop-minimum,half+skip-1)
        for x in range(l+(-l)%step,u+1,step):
            mask=1<<(x%6)
            if not free&mask:continue
            for y in (x+half-skip,x+half+skip):
                if first and ((x%12<6)!=(y-x>half)):continue
                if y>period-minimum or any(abs(z-y)<minimum for z in known):continue
                yield from visit(x,free^mask,sorted([*known,y]),seen+[x])
    for y in ([half+skip] if first else [half-skip,half+skip]):
        yield from visit(0,62,[y],[0])
def lift_three(primary,cap):
    """A physical rotation projects to exactly one group residue modulo ten.
    Its even and odd hits have the same six-slot separation up to 120 jobs.
    """
    count=0
    for h in primary:
        x=sorted(h,key=lambda r:r%12)
        lifts=[]
        for j in range(6):
            delta=(x[j+6]-x[j])%120
            require(delta in (54,66),'short projection')
            lifts.append([(x[j]+120*b,(x[j]+120*b+delta+120)%360) for b in range(1 if j==0 else 3)])
        from itertools import product
        for chosen in product(*lifts):
            t=[v for z in chosen for v in z]
            if max(ring_gaps(t,360))<=cap:count+=1
    return count
def first_slot_sign():
    # A perfect matching between two cycles with two neighboring choices per
    # vertex is uniform: switching direction would assign an odd hit twice.
    for q in (10,30):
        for shift in (q//2,q//2+1):
            seq=[(i//2+(i%2)*shift)%q for i in range(q)]
            require(len(set(seq))==q-(shift>q//2),'first complete block')
def proof():
    first_slot_sign()
    rows=[]
    for q,goal,first,dist,step in [(30,31,False,6,1),(30,33,True,6,1),(10,19,False,6,1),(30,35,False,30,5)]:
        a=list(shapes(q,goal-1,first,dist,step));b=list(shapes(q,goal,first,dist,step))
        require(not a and b and len(set(b))==len(b),'search bound')
        rows.append(dict(q=q,require_first=first,pair_displacement=dist,multiple=step,
            cap=goal,smaller=0,solutions=len(b),sorted_digest=digest(dump(sorted(b)))))
        if q==10:short=b
    three=[lift_three(short,limit) for limit in (37,38)]
    require(three==[0,24] and [r['solutions'] for r in rows]==[12,3,1012,12],'normalized row witnesses')
    return dict(normalized=rows,three_lifts=len(short)*3**5,three_at_37_38=three)
def verify():
    q=measures()
    for x in q:
        if x['kind'] not in FOLDS:continue
        m=x['m'];k=x['kind'];a=x['groups'];b=x['fixed_copy']
        def worst(v):return [v[c]['longest'] for c in ('all','slot','slot_mark')]
        require(x['min_strips_per_six']==min(6*m,30) and
            worst(a)=={'first180':[33,31,30],'tight31':[31,31,30],
              'three':[19,11,10],'six':[5,5,5]}[k],'group timing')
        require(worst(b)=={'first180':[33,31,30],'tight31':[31,31,30],
              'three':[38,31,30],'six':[35,35,30]}[k],'single transfer timing')
        require(all(a[s]['blind']==b[s]['blind']==0 for s in a),'permanent blind spots')
        require(k=='tight31' or a['slot']['miss_180']==0,'first cover')
    return dict(source=digest((HERE/'tap_phase.py').read_bytes()),policies=OFFSETS,rows=q,proof=proof(),
                measured_device=False,credited_operations=0)
if __name__=='__main__':
    dest=HERE/'tap_phase.json'
    out=verify()
    if sys.argv[1:]==['--write']:
        with dest.open('xb')as f:f.write(dump(out)+b'\n')
    else:require(len(sys.argv)==1,'arguments')
    require(dest.read_bytes()==dump(out)+b'\n','public proof')
    print('One-residue witnesses',*[d['solutions']for d in out['proof']['normalized']],out['proof']['three_at_37_38'])
