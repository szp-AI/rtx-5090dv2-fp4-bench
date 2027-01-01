"""Same FP4 output strip and segment interval, repeated on six selected jobs.
This is a CPU audit of opportunities to detect synthetic faults, not measured errors.
"""
import sys,collections
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE if (HERE/'burst_audit.py').is_file() else HERE.parent/'public'
sys.path.insert(0,str(ROOT))
from burst_audit import sequence,b,intervals,curve,score,require,digest,dump
REV='a6ba6b173dcec100178b37f294523ced18e3c0c9'
FILES={"r119/rotate119.py":"b2f714cfcd20c3acb5e82f1e0183fdda321e2ed6726f5ad1641b79e288571126","r120/queue120.py":"6823fb48eacb0fd8d912e7ebab1a3323079d526590887d64854a33774bd608bb","r123/perm123.py":"433c11f9d71037b2ba1ddbff52b5235cc4a8560aa66fe96ea2ce4ee1c5ec0e00","r124/queue124.py":"019f9f55c84c6294bfff62b547960fc22924c4d1ce1eb734e755c3981732e964","r123/README.md":"453d5517b3c1f33f6dfe012bf881a49f63abeaca5390786ea98d85920f59606d","r124/README.md":"c5f521692a3d6ed33f007087c1e43921f808a959e80c2035973614a0b9ffe2a0","r120/README.md":"62ff9f13b3ea7a9096d75aeac39ad3f5b16bcd9a4ffb2b0a688605ce51b2818e"}
PHASE={1:(0,25,20,3,28,23,15,10,5,18,13,8),
  3:(0,16,3,22,8,27,14,0,19,6,25,12),6:(0,3,6,9,12,15,13,16,19,22,25,28)}
PHYSICAL=(0,1,3,6,7,9,12,14,15,18,20,21,23,26,27,29,2,4,5,8,10,11,13,16,17,19,22,24,25,28)
def rotations(case,key):
    m=b.FOLDS[key]
    if case=='R124':
        phases=[(PHASE[m][i%12]+i//12)%30 for i in range(360)]
        return [13*PHYSICAL[j]%30 for j in phases] if m==1 else phases
    return sequence({'R112':'initial','R120':'R119','76f5553':'corrected'}[case],key)
def coverage(m,r,s):
    n=len(r)
    return [curve(m,[r[(i+j*s)%n] for j in range(6)])for i in range(n)]
def report(rows,ref):
    counts=list(map(score,rows))
    minimum=min(counts)
    return dict(worst=minimum,first=counts.index(minimum),best=max(counts),
        below=sum(a<score(f) for a,f in zip(counts,ref,strict=True)),
        total=sum(counts),hist=sorted([x,n] for x,n in collections.Counter(counts).items()),
        floor=[min(t) for t in zip(*rows,strict=True)],digest=digest(dump(rows)))
def example(r,s):
    # Slot zero, group 28, starting at boundary zero and ending at 23 inclusive.
    return [[i,(28-7*r[i])%30]for i in range(0,6*s,s)if(28-7*r[i])%30<24]
def rec(case,key):
    m=b.FOLDS[key];r=rotations(case,key);prior=rotations('R120',key)
    require(len(r)==360 and set(r)==set(range(30)),'period')
    if case!='R112':
        require(all(len(set(r[k::12]))==30 for k in range(12)),'copy/slot/marker')
    details=[report(coverage(m,r,s),coverage(m,prior,s)) for s in (1,6,12)]
    return dict(case=case,name=key,m=m,series=details,intervals=intervals(m,r),signature=digest(bytes(r)),
        checks=example(r,6) if m==1 else None)
def full():
    rows=[]
    for key in b.FOLDS:
        for case in ['R112','R120','76f5553','R124']:
            if key!='tight31' or case=='76f5553':rows.append(rec(case,key))
    by={(v['case'],v['name']):v for v in rows}
    old=by['R120','first180']
    require([c[0]for c in old['checks']]==[6,12,18,24],'old example')
    for pair in [('76f5553','first180'),('76f5553','tight31'),('R124','first180')]:
        require(not by[pair]['checks'] and by[pair]['series'][1]['worst']==7250,'slot example')
    for key in ['three','six']:
        z=by['R124',key]['series']
        for i,other in enumerate(['R112','R120','R120']):
            bound=by[other,key]['series'][i]['floor']
            require(all(x>=y for x,y in zip(z[i]['floor'],bound,strict=True)),'reference minima')
    return dict(schema='recurrence-1',external=REV,sources=FILES,physical=PHYSICAL,phase=PHASE,
        model='same output, one nonempty contiguous interval, six occurrences',
        steps=[1,6,12],starts=360,combinations=13950,cases=rows,device=False,credited_ops=0)
if __name__=='__main__':
    f=HERE/'reuse_audit.json'
    u=full()
    if sys.argv[1:]==['--write']:
        with f.open('xb')as out:out.write(dump(u)+b'\n')
    else:require(len(sys.argv)==1,'arguments')
    require(f.read_bytes()==dump(u)+b'\n','same evidence')
    for x in u['cases']:
        print(x['name'],x['case'],*[v['worst']for v in x['series']],x['checks']or'')
