"""Local diagnostic for a complete original paired-four-v1 screen.

Use python -I -B carry.py RELEASE --review PRIVATE_SCREEN. No device mode.
Only aggregate directions and overlap counts are printed, never timestamps.
"""
import argparse
from collections import defaultdict
from fractions import Fraction
import gzip
from itertools import combinations,product
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
TIMES=('wall_ns','event_ns','inner_ns','included_ns')


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def sign(x):
    return int(x>0)-int(x<0)


def contrasts(data,plan):
    # Keep all physical rows for lag selection, including warm-up and primers.
    # Incomplete history at the very start is excluded only from that match.
    arms=[row[0] for row in data]
    records=[]
    for index,side,pair in product((3,4),range(2),range(2)):
        ids=[i for i,row in enumerate(plan) if row[:4]==('score',index,side,pair)]
        require(len(ids)==128,'layer size')
        raw=[sum(data[i][j]*(-1 if arms[i]==14 else 1) for i in ids) for j in range(1,5)]
        checks=[]
        for a,b in combinations(range(1,17),2):
            cells=defaultdict(lambda:[[],[]])
            for i in ids:
                if i>=b:
                    cells[arms[i-a],arms[i-b]][int(arms[i]!=14)].append(data[i])
            weight=0
            delta=[Fraction(0)]*4
            for x,y in cells.values():
                n=min(len(x),len(y))
                if not n:
                    continue
                weight+=n
                for j in range(1,5):
                    left=sum(row[j] for row in x)
                    right=sum(row[j] for row in y)
                    delta[j-1]+=Fraction(n*(right*len(x)-left*len(y)),len(x)*len(y))
            checks.append([a,b,weight,*map(sign,delta)])
        records.append(dict(index=index,side=side,pair=pair,raw=raw,checks=checks))
    return records


def diagnose(root,doc,*,occupancy=None,simulation=False):
    require(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    directory=Path(occupancy or HERE).resolve()
    sys.path.insert(0,str(directory))
    import support
    require(Path(support.__file__).resolve()==directory/'support.py','source directory')
    prior=support.analyze(root,doc,simulation=simulation,occupancy=directory)
    support.verify_node(prior,doc,directory)
    screen=support.screen_module(directory)
    plan,_=screen.trial_plan(screen.BALANCED)
    data=[[r['shared_bytes']//1024,r['wall_ns'],r['event_ns'],r['inner_ns'],
           r['checked_ns']-r['include_start']] for r in doc['rows']]
    actual=contrasts(data,plan)
    second=subprocess.check_output(['node',HERE/'pair_check.cjs'],
                       input=json.dumps(data).encode('ascii'),timeout=45)
    require(json.loads(second)==actual,'independent lag audit')
    layers=[]
    for result in actual:
        raw=list(map(sign,result['raw']))
        checks=result['checks']
        warnings=[]
        for a,b,n,*direction in checks:
            # Flag a tie or reversal of any observed nonzero direction.
            changed=[TIMES[i] for i,k in enumerate(raw) if k and k!=direction[i]]
            if not n or changed:
                warnings.append([a,b,n,changed])
        focus=next(v for v in checks if v[:2]==[4,8])
        layers.append(dict(index=result['index'],side=result['side'],pair=result['pair'],
                           raw_signs=raw,lag4_8_weight=focus[2],lag4_8_signs=focus[3:],
                           minimum_weight=min(v[2] for v in checks),alerts=warnings))
    return dict(qualification=None,simulation=simulation,timers=TIMES,
                joint_review_only=True,comparisons=len(layers)*120,
                sensitive=any(v['alerts'] for v in layers),layers=layers)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument('root',type=Path)
    cli.add_argument('--review',type=Path,required=True)
    args=cli.parse_args()
    try:
        with gzip.open(args.review,'rb') as f:
            report=diagnose(args.root,json.load(f))
        print(json.dumps(report,separators=(',',':'),allow_nan=False))
    except (ValueError,RuntimeError,KeyError,IndexError,OSError,TypeError,EOFError,
            subprocess.SubprocessError,ImportError):
        raise SystemExit('Unable to verify this local screen. No diagnostic issued.') from None
