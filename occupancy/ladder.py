"""Offline c8x64 design only. No device calls or acceptance path."""
from collections import Counter
from hashlib import sha256
from itertools import product, combinations
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
IMAGE = '2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2'
K = 1024
# In the order 5, 4, 3 blocks. Keep the half KiB in integer bytes.
SIZES = (17408, 22016, 29696)
PRIMERS = (((0,2,0,0),(2,2,0,0),(1,1,1,2)), ((2,2,0,2),(2,2,2,0),(2,1,0,0)))
SCORES = ((0,1,1,0),(0,1,2,2),(1,0,1,0),(1,0,2,2),(2,2,1,2),(1,2,1,2))


def need(ok, why):
    if not ok:
        raise ValueError(why)


def model(n, budget=100*K):
    return min(1536//256, 65536//(40*256), budget//(n+K))


def match():
    # Independent of the timing design. Infer all equal-footprint choices
    # anchored to the original 14 and 29 KiB controls.
    total = 6*(14*K+K)
    need(total == 3*(29*K+K), 'anchors')
    out=[]
    for blocks in range(6,1,-1):
        per, rem = divmod(total,blocks)
        n = per-K
        need(not rem and 0<=n<=48*K and model(n)==blocks,'infeasible model')
        out.append([n,blocks,8*blocks,(6+blocks-1)//blocks,model(n,128*K)])
    return out


def layer(side):
    vectors = PRIMERS[side]+SCORES[::1-2*side]
    seeds = list(product(range(3),repeat=3))[::1-2*side]
    return [[SIZES[sum(x*y for x,y in zip(v,s+(1,)))%3] for v in vectors] for s in seeds]


def validate(rows):
    need(len(rows)==27 and all(len(r)==9 and all(type(n) is int and n in SIZES for n in r)
                               for r in rows),'row format')
    for j,k in combinations(range(9),2):
        need(Counter((r[j],r[k]) for r in rows)==
             Counter({p:3 for p in product(SIZES,repeat=2)}),'pair')
    for i in range(3,9):
        for j,k in combinations((1,2,3),2):
            need(len({(r[i-j],r[i-k],r[i]) for r in rows})==27,'two predecessors')
    hist=Counter(tuple(r[j:j+4]) for r in rows for j in range(6))
    need(hist==Counter({p:2 for p in product(SIZES,repeat=4)}),'three predecessors')
    positions=[[9*i+j for i,r in enumerate(rows) for j in range(3,9) if r[j]==n] for n in SIZES]
    moments=[[sum(x**k for x in group) for group in positions] for k in range(4)]
    need(all(len(set(a))==1 for a in moments[:3]),'drift')
    return moments


def controls(rows):
    # Exact aggregate contrast on equal-sized cells: weights [5,-8,3].
    # Synthetic integer costs, not collected durations.
    def score(cost):
        totals=Counter()
        for i,r in enumerate(rows):
            for j in range(3,9):
                totals[r[j]]+=cost(r,j,9*i+j)
        return sum(w*totals[n] for w,n in zip((5,-8,3),SIZES))
    return [
        score(lambda r,j,x: 2*x*x+13*x+7*r[j]+sum((i+3)*r[j-i] for i in (1,2,3))),
        score(lambda r,j,x: int(tuple(r[j-3:j])==(17408,22016,29696))),
        score(lambda r,j,x: int(r[j]==22016)),
        score(lambda r,j,x: int(j==3 and r[:3]==[17408]*3)),
    ]


def build():
    rows=[layer(0),layer(1)]
    moments=[validate(r) for r in rows]
    need([r[3:][::-1] for r in rows[0][::-1]]==[r[3:] for r in rows[1]],'reverse')
    need(len(set(a+b for a,b in zip(moments[0][3],moments[1][3])))==1,'pooled cubic')
    costs=[controls(r) for r in rows]
    need(all(c[:3]==[0,0,-432] and c[3] for c in costs),'sensitivity')
    # Each input has its own opposing directions. Reverse the order of sides on input 4.
    schedule=[['layout',0,-1,n] for n in SIZES]+[['warm',1,-1,n] for n in SIZES[::-1]]
    for index,side in [(3,0),(3,1),(4,1),(4,0)]:
        for r in rows[side]:
            schedule.extend([['prime' if j<3 else 'score',index,side,n] for j,n in enumerate(r)])
    return dict(offline=True,qualification=None,image=IMAGE,ladder=match(),moments=moments,
                synthetic_contrasts=costs,schedule=schedule)


def validate_bytes(queries, calls):
    """Check byte counts only. No ranking, timing or result authentication."""
    expected=[(0,6)]+[(n,b) for n,b,*_ in match()]
    need(len(queries)==len(expected),'query count')
    for pair,want in zip(queries,expected):
        need(len(pair)==2 and all(type(x) is int for x in pair) and tuple(pair)==want,
             'capacity or query bytes')
    schedule=build()['schedule']
    need(len(calls)==len(schedule),'call count')
    for row,want in zip(calls,schedule):
        need(len(row)==4 and all(type(x) is int for x in row[1:]) and list(row)==want,
             'dispatch bytes or order')
    return dict(matched=len(calls),qualification=None)


def check_host(root):
    data=(root/'r61/host.json').read_bytes()
    need(sha256(data).hexdigest()=='acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96',
         'R61 source')
    arm=json.loads(data)['arms']['c8x64']
    need((arm['image'],arm['grid'],arm['nt'],arm['reg'])==(IMAGE,1020,256,40),'arm')


if __name__=='__main__':
    need(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,'python -I -B ladder.py ROOT')
    check_host(Path(sys.argv[1]))
    plan=build()
    subprocess.run(['node','--permission','--allow-fs-read=.','ladder.cjs'],cwd=HERE,
                   input=json.dumps(plan).encode(),check=True,timeout=30)
    print(json.dumps({k:v for k,v in plan.items() if k!='schedule'}))
