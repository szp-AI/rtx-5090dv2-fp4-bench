"""Offline static and synthetic regressions. No driver calls."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import layout24 as g
import compile24 as cc
import design24 as plan
from layout24 import need


def reject(fn):
    try:
        fn()
    except (ValueError,subprocess.CalledProcessError):
        return
    raise AssertionError('negative control accepted')


def source_check(unit,spec,head):
    """Check the actual emitted operands against coordinates, without compiling."""
    kind,style,depth=spec
    need(unit.startswith(head),'K128 operation')
    body=unit[len(head):].strip().splitlines()
    body=[s.strip() for s in body]
    need('const u wi=(blockIdx.x*blockDim.x+threadIdx.x)/32;' in body and
         'const u w=wi%8, lane=threadIdx.x%32, first=3*(wi/8), col=4*(w%2);' in body and
         'const u r=16*row+lane/4, c=8*col+2*(lane%4);' in body and
         'for(int h=0;h<4;++h)out[tile*8192+(r+8*(h/2))*64+c+h%2]=d[h];' in body,
         'lane mapping')
    need(all(f'(blockDim.x=={n} && gridDim.x=={b})' in unit for b,n in g.SHAPES),
         'entry shapes')
    groups=2 if kind=='split' else 3
    loads=set()
    calls=[]
    stores=[]
    for j in range(24):
        p=0 if kind=='split' and j<16 else 1 if kind=='split' else j//8
        u,v=divmod(j if kind=='split' and j<16 else j%8,4)
        panel='w/4' if kind=='split' and not p else str(2 if kind=='split' else p)
        row='4*((w/2)%2)' if panel=='w/4' else '2*(w/2)'
        loads.update([f'const u t{p}=first+{panel}, r{p}={row}, s{p}=desc[9*t{p}+8];',
                      f'const u m{p}_{u}=desc[9*t{p}+r{p}+{u}];',
                      f'const Q a{p}_{u}=panels[(48*t{p}+r{p}+{u})*32+lane];',
                      f'const Q b{p}_{v}=panels[(48*t{p}+8+col+{v})*32+lane];'])
        calls.append(f'op(d[{j}],a{p}_{u},b{p}_{v},m{p}_{u},s{p},s{p});')
        stores.append(f'store(out,t{p},r{p}+{u},col+{v},lane,d[{j}]);')
        for w in range(8):
            large=kind=='split' and j<16
            target=(int(w>=4) if large else 2 if kind=='split' else p,
                    (4*int(w%4>=2) if large else 2*(w//2))+u,4*(w%2)+v)
            need(target==g.route(kind,w,j),'reference routing')
    seen=[s for s in body if re.match(r'const [uQ] [tmab]\d',s)]
    need(Counter(seen)==Counter(loads) and len(seen)==5*groups+12,'read set')
    idx=body.index('float d[24][4]={};')
    ordered=[calls[x] for x in g.order(style)]
    expect=['if(n==1){',*ordered,*ordered,'}else{',f'#pragma unroll {depth}',
            'for(unsigned k=0;k<65536u;++k){',*ordered,'}','}',*stores,'}']
    need(body[idx+1:]==expect,'layout, loop or output mapping')


def check_builds(root):
    doc=json.loads(plan.read(HERE/'compiled.json',plan.COMPILED))
    head=g.prefix(root)
    for row,spec in zip(doc['rows'],g.cases(),strict=True):
        need(row['case']==list(spec) and row['ab']==row['chains']==24 and
             sum(a*n for a,n in row['gaps'])==row['mma']*24 and
             sum(n for _,n in row['gaps'])==row['mma']==24*spec[-1],'loop volumes')
        src=g.source(head,*spec)
        source_check(src,spec,head)
        need(sha256(src.encode()).hexdigest()==row['source'],'frozen unit')
    need(doc['addresses']==g.check(),'independent routes')
    for a,b in [('s1,s1','s0,s0'),('9*t2+8','9*t1+8'),('c+h%2','c+h/2'),
                ('m2_1,s2','m2_0,s2'),('t2,r2+1,col+3','t1,r2+1,col+3'),
                ('blockDim.x==128','blockDim.x==64'),('k<65536u','k<65535u')]:
        need(a in src,'fault pattern')
        reject(lambda:source_check(src.replace(a,b,1),spec,head))


def synthetic_chains():
    body=[]
    for step in range(4):
        for j in range(24):
            c=4*j
            d=c
            if j==0:
                c=96 if step%2 else 0
                d=0 if step%2 else 96
            body.append(f'{cc.MMA} R{d}, R{100+4*(j//4)}, R{128+4*(j%4)}, R{c}, R176, R177, URZ, 0x0')
    item=cc.chains(body,4,'even')
    need(item==dict(chains=24,distinct_d=25,renamed=4,ab=24,gaps=[[24,96]]),'renaming')
    for a,b in [('R96','R4'),('R100','R108'),('R128','R132'),('R0, R176','R32, R176')]:
        v=body.copy()
        v[0]=v[0].replace(a,b,1)
        need(v!=body,'mutation')
        reject(lambda:cc.chains(v,4,'even'))
    reject(lambda:cc.chains(body+['MOV R1, R120'],4,'even'))


def check_schedule(root):
    summary=plan.summary(root)
    need(summary==json.loads((HERE/'plan.json').read_bytes()),'frozen schedule')
    jobs=plan.design(root)
    for i in range(3,9):
        for side in (0,1):
            scored=[(j,t) for j,(phase,k,d,t,n) in enumerate(jobs)
                    if phase=='score' and k==i and d==side]
            totals=Counter()
            for j,t in scored:
                # An arbitrary deterministic lookup of both previous labels.
                x,y=[('q0',*plan.LABELS).index(u[3]) for u in jobs[j-2:j]]
                totals[t]+=30000000+1100*(x+1)**2*(y+2)
            need(len(totals)==6 and len(set(totals.values()))==1,'two-step history')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    root=p.parse_args().root.resolve()
    check_builds(root)
    synthetic_chains()
    check_schedule(root)
    print('Passed all 24 units, both routes, cyclic chain and order controls.')
