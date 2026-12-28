"""Alternative static order only. Does not accept or create a device receipt.

Print a summary or pass --dump for the 1,286 launch slots. No GPU imports.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations,groupby,product
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
PAIRS=((14,29),(14,0))
BLOCKS=((3,0,4,1),(2,9,8,5),(6,10,13,7),(11,14,15,12))
# Columns in each group of 20 are four primers followed by 16 scores.
# Per-row deviations from the original sum of 60 are +6,+6,-2,-10.
STRINGS=(('01000100110110001011','01101100000011111001',
          '01010101110010011010','01111101000111101000'),
         ('00100010111001001101','00110110000011111100',
          '10101010011011000101','10111110100001110100'))
PIN='747add88175c89ffe3676819c59d5cc8fa574dd124c862e2125b6691c0b0141b'


def need(ok,why):
    if not ok:
        raise ValueError(why)


def proposal():
    for n in (0,14,29):
        yield 'layout',0,0,-1,-1,-1,n
    for n in (29,14,0):
        yield 'warm',1,0,-1,-1,-1,n
    for half in (0,1):
        for slot in range(16):
            k=next(i for i,g in enumerate(BLOCKS) if slot in g)
            j=BLOCKS[k].index(slot)
            index,side=3+k//2,k%2
            invert=half ^ int(k==3)
            order=half ^ (index-3) ^ side
            for pair in (order,1-order):
                for pos,b in enumerate(STRINGS[side][j],-4):
                    yield ('prime' if pos<0 else 'score',index,side,pair,j+4*half,
                           pos if pos<0 else pos%8,PAIRS[pair][int(b)^invert])


def overlap(x,y):
    return sum((Counter(x)&Counter(y)).values())


def layer(plan,index,side,pair):
    arms=[r[-1] for r in plan]
    ids=[i for i,r in enumerate(plan) if r[:4]==('score',index,side,pair)]
    words=Counter()
    quads=Counter()
    positions=Counter()
    history=Counter()
    moments=[0]*4
    for i in ids:
        j=(i-10)%20
        need(j<16 and plan[i][5]==j%8,'score index')
        need(all(plan[t][1:5]==plan[i][1:5] for t in range(i-4,i)),'missing primers')
        bits=tuple(PAIRS[pair].index(arms[t]) for t in range(i-4,i+1))
        words[j%4,bits]+=1
        quads[j%8,bits[1:]]+=1
        positions[j,bits[-1]]+=1
        if j>=4:
            history[j,arms[i-8],arms[i]]+=1
        for k in range(4):
            moments[k]+=(2*bits[-1]-1)*i**k
    need(len(quads)==len(words)==len(ids)==128,'history coverage')
    need(len(positions)==32 and set(positions.values())=={4},'physical balance')
    need(not any(moments),'ordinal polynomial drift')
    strata=[[i for i in ids if arms[i]==n] for n in PAIRS[pair]]
    def match(fn,lag):
        a,b=[[fn(i) for i in subset if i>=lag] for subset in strata]
        return overlap(a,b)
    delays=[sum(arms[i-4]==29 and arms[i-8]==14 for i in subset) for subset in strata]
    entry=dict(index=index,side=side,pair=pair,delays=delays,
               matched=match(lambda i:((i-10)%20,arms[i-8]),8),
               joint=match(lambda i:(arms[i-4],arms[i-8]),8))
    weights=[match(lambda i:(arms[i-a],arms[i-b]),b)
             for a,b in combinations(range(1,17),2)]
    return entry,weights,len(history)==48 and set(history.values())=={2}


def audit(plan):
    slots=[]
    weights=[]
    alternate=plan==list(proposal())
    for key in product((3,4),(0,1),(0,1)):
        row,one,balanced=layer(plan,*key)
        slots.append(row)
        weights.extend(one)
        if alternate:
            need(balanced and row['delays'][0]==row['delays'][1],'new support')
    counts=Counter(row[-1] for row in plan)
    need(counts=={0:322,14:642,29:322},'reservation counts')
    return dict(layers=slots,minimum=min(weights),weight_sum=sum(weights),
                tests=len(weights),under_32=sum(n<32 for n in weights),
                longest_run=max(len(list(g)) for _,g in groupby(r[-1] for r in plan)))


def check(occupancy):
    from importlib.util import module_from_spec,spec_from_file_location
    spec=spec_from_file_location('local_support',occupancy/'support.py')
    helper=module_from_spec(spec)
    spec.loader.exec_module(helper)
    screen=helper.screen_module(occupancy)
    old,_=screen.trial_plan(screen.BALANCED)
    plan=list(proposal())
    raw=json.dumps(plan,separators=(',',':')).encode('ascii')
    need(sha256(raw).hexdigest()==PIN and plan[:6]==old[:6],'plan identity')
    for s in STRINGS:
        sums=[sum(i for i,b in enumerate(q[4:]) if b=='1') for q in s]
        need(sums==[66,66,58,50],'first moments')
    before=audit(old)
    after=audit(plan)
    other=json.loads(subprocess.check_output(['node',HERE/'bridge_check.cjs'],input=raw,timeout=30))
    need(other==after,'independent physical order')
    return dict(device_run=False,qualification=None,plan_sha256=PIN,
                original=before,alternate=after)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--occupancy-dir',type=Path,default=HERE)
    ap.add_argument('--dump',action='store_true')
    a=ap.parse_args()
    summary=check(a.occupancy_dir.resolve())
    if a.dump:
        print(json.dumps(list(proposal()),separators=(',',':')))
    else:
        print(json.dumps(summary,indent=2))
