"""Offline design for six synthetic input slots. No device entry point."""
from collections import Counter
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ARMS = ['q0',0,2,10,21,23]
PLAN = '012345 245130 530412 124053 453201 301524'.split()
ALL = '012345'
PAIRS = list(permutations(ALL,2))


def require(ok,why):
    if not ok:
        raise ValueError(why)


def squares():
    # Normalize program names by the first input, sort inputs by first slot.
    options = [[] for _ in ALL]
    for p in permutations(ALL):
        if all(a!=b for a,b in zip(ALL,p)):
            options[int(p[0])].append(''.join(p))

    def extend(rows):
        if len(rows)==6:
            yield rows
            return
        for p in options[len(rows)]:
            if all(all(a!=b for a,b in zip(p,r)) for r in rows):
                yield from extend(rows+[p])
    yield from extend([ALL])


def counts(s,lag,width):
    return Counter((a,b) for i,(a,b) in enumerate(zip(s,s[lag:]))
                   if i//width==(i+lag)//width)


def audit(template):
    def stream(square):
        return ''.join(p[i] for p in square for i in template)

    stages = [0]*5
    finalists = []
    for q in squares():
        stages[0]+=1
        s=stream(q)
        for width,lo in [(6,4),(36,6)]:
            d=counts(s,2,width)
            if any(d[a,a] for a in ALL) or any(d[k] not in (lo,lo+2) for k in PAIRS):
                break
        else:
            stages[1]+=1
            d=counts(s,1,36)
            if any(d[a,a]!=1 for a in ALL) or any(d[k] not in (6,7) for k in PAIRS):
                continue
            stages[2]+=1
            triples={s[i:i+3] for i in range(214) if i//36==(i+2)//36 and len(set(s[i:i+3]))==3}
            if len(triples)==120:
                stages[3]+=1
                finalists.append(q)
    require(finalists==[sorted(PLAN)],'normalized family')
    eligible=[]
    for q in permutations(finalists[0]):
        d=counts(stream(q),2,216)
        if not any(d[a,a] for a in ALL):
            stages[4]+=1
            eligible.append((max(d.values()),sum(v*v for v in d.values()),q))
    score=min(eligible)[:2]
    best=[q for a,b,q in eligible if (a,b)==score]
    require(tuple(PLAN) in best,'boundary criterion')
    s=stream(PLAN)
    hist=[]
    for lag,width in [(1,6),(1,36),(1,216),(2,6),(2,36),(2,216),(4,216)]:
        d=counts(s,lag,width)
        hist.append([lag,width,sum(d[a,a] for a in ALL),sorted(d[k] for k in PAIRS)])
    return dict(stages=stages,score=score,tied=len(best),hist=hist,sequence=s)


def main(folder):
    for name,digest in [('matched82.py','066ac0d86f1b7e8692d99945aa7445892d3148e6b56dbe58b8fa5de4f7f89d7c'),
                        ('matched82.cjs','afe9a5f101f07eeab3a51ed402aeecf23679c9875daba911bc6b55dd97cbce1a')]:
        require(sha256((HERE/name).read_bytes()).hexdigest()==digest,'dependency '+name)
    sys.path.insert(0,str(HERE))
    import matched82
    report=matched82.run(folder.resolve(),None)
    original=report.pop('optional_order')
    result=audit([ARMS.index(a) for row in original[0] for a in row])
    independent=json.loads(subprocess.check_output(['node',HERE/'balance82.cjs'],timeout=90))
    require(json.loads(json.dumps(result))==independent,'cross-check')
    # Apply to the existing schedule, explicitly undoing its input rotation.
    plan=[[[ARMS[int(p[(ARMS.index(a)-x)%6])] for a in row] for row in block]
          for x,(p,block) in enumerate(zip(PLAN,original,strict=True))]
    require(''.join(str(ARMS.index(a)) for block in plan for row in block for a in row)
            ==result['sequence'],'plan export')
    for block in plan:
        require(all(a==b[::-1] for a,b in zip(block,block[::-1])),'mirror')
        require(all(set(col)==set(ARMS) for col in zip(*block)),'position')
        require(len({(a,b) for row in block for a,b in zip(row,row[1:])})==30,'neighbors')
    report.update(balance=result,offline_order=plan)
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main(Path(sys.argv[1]))
