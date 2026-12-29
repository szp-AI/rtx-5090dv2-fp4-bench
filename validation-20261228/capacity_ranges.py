"""Replay the two latency ranges in R78. Read public evidence only. No GPU calls."""
from collections import Counter, defaultdict
from itertools import permutations
from pathlib import Path
from hashlib import sha256
import argparse, gzip, json

HERE=Path(__file__).resolve().parent
ID='0019ef1502dc99a1f16958bd91635b84a9773325a95421985c6ac487bf700a31'
PLAN='a3515fed23d1b6fca87d856360d76028964ab8004d10a7b62ae662e9f282426e'
OPS=70093866270720
ARMS={'q0':0,'free':0,'level':14336,'half':29696}
METRICS='sm__cycles_elapsed.sum sm__cycles_active.sum sm__inst_executed_pipe_tensor.sum smsp__warps_eligible.sum smsp__warps_active.sum'.split()
CLOCKS=('wall_ns','inside_ns','event_ns')
def check(good,why):
    if not good:raise ValueError(why)
def source(folder):
    b=(Path(folder)/'capture78.json.gz').read_bytes()
    check(sha256(b).hexdigest()==ID,'use original R78 capture')
    return json.loads(gzip.decompress(b))
def decode(doc):
    check(doc['plan']==PLAN and doc['complete'] is True and doc['seen'] is True and doc['verified_inputs']==18,'incomplete')
    check(doc['capacity']==dict(q0=3,free=6,level=6,half=3),'capacity')
    groups=doc['groups']
    rows=doc['rows']
    check(len(groups)==48 and len(rows)==2316,'length')
    last=0
    for j,r in enumerate(rows):
        check(r['words']==4177920 and r['boundaries'] is True and r['errors']==0,'receipt')
        check(r['tag'] in ARMS and r['shared']==ARMS[r['tag']],'bytes')
        check(last<r['include_start']<=r['begin_ns']<=r['submit_ns']<r['end_ns']<r['checked_ns'],'timing')
        check(r['wall_ns']==r['end_ns']-r['begin_ns'] and r['inside_ns']==r['end_ns']-r['submit_ns'],'wall')
        check(all(type(r[k]) is int and r[k]>0 for k in CLOCKS),'clocks')
        last=r['checked_ns']
        if j<12:
            check((r['phase'],r['tag'],r['index'],r['slot'])==
                  ('layout' if j<4 else 'warm',list(ARMS)[j%4],j//4,j%4),'prefix')
    schedules=list(permutations(['free','level','half']))
    plain=[];profiled=[]
    for g,collector in enumerate(groups):
        turn,place=divmod(g//2,6)
        source=(place+turn)%6
        on=bool((place+g)%2)
        ring=['q0',*schedules[source]]
        seq=[ring[(turn+block+shift)%4] for block in range(4) for shift in (0,1,3,2)]
        if on:
            check(collector['manual'] is True and collector['passes']==1 and collector['dropped']==0 and
                  collector['metrics']==METRICS,'counter collection')
            check(all(len(collector[k])==16 for k in ('raw','planned','event_ns')),'ranges')
        else:check(collector is None,'off')
        for side in range(3):
            for slot,tag in enumerate(seq):
                r=rows[12+48*g+16*side+slot]
                marked=on and side==1
                check([r[k] for k in ('phase','tag','slot','index')]==
                      ['profiled' if marked else 'plain',tag,slot,source+3],'order')
                v=dict(r,off=not on,pair=g//2,side=side)
                if not marked:
                    plain.append(v)
                    continue
                name=f'x{slot:02d}_{tag}_{source+3}_{slot}'
                raw=collector['raw'][slot]
                check(collector['planned'][slot]==name==raw['name'] and
                      collector['event_ns'][slot]==r['event_ns'],'association')
                values=raw['counters']
                check(all(type(k) in (float,int) and 0<k<2**53 and int(k)==k for k in values),'counter type')
                e,a,t,b,w=map(int,values)
                check(e>=a and b<=w and t*32768==OPS,'counters')
                profiled.append(dict(v,E=e,A=a,T=t,R=b,W=w))
    check(len(profiled)==384 and len(plain)==1920,'range count')
    return plain,profiled

def stats(rows,counts=False):
    out={'n':len(rows)}
    for key in CLOCKS:
        v=[r[key] for r in rows]
        out[key]=[min(v),max(v),sum(v)]
    if counts:
        out['sums']={k:sum(r[k] for r in rows) for k in 'EATRW'}
        out['AE_ppm']=[f(1000000*r['A']//r['E'] for r in rows) for f in (min,max)]
    return out
def mixed(half,off,depth):
    bins=defaultdict(list)
    for r in half:
        if r['slot']>=depth and (not off or r['off']):
            bins[r['pair'],r['slot']].append(r)
    n=3 if off else 5
    counts=Counter()
    for group in bins.values():
        check(len(group)==n,'repeats')
        counts[sum(v['wall_ns']>33000000 for v in group)]+=1
    return [counts[i] for i in range(n+1)]
def split(rows,cond):
    return [stats([v for v in rows if cond(v)==flag],'A' in rows[0]) for flag in (False,True)]
def summary(doc):
    plain,profiled=decode(doc)
    arms={k:stats([r for r in plain if r['tag']==k]) for k in ARMS}
    half=[r for r in plain if r['tag']=='half']
    prof=[r for r in profiled if r['tag']=='half']
    ranges=split(half,lambda r:r['wall_ns']>33000000)
    active=split(prof,lambda r:10*r['A']<9*r['E'])
    clean=split([r for r in half if r['off']],lambda r:r['wall_ns']>33000000)
    for groups,bound in [(ranges,33000000),(clean,33000000),(active,35000000)]:
        check(all(groups[0][k][1]<bound<groups[1][k][0] for k in CLOCKS),'range separation')
    # Each single-launch rate in TOPS is OPS / (1000 * elapsed_ns).
    check(all(OPS*10000<23117824*1000*r[k] for r in plain for k in CLOCKS),'observed launch range')
    return dict(capture=ID,plan=PLAN,ops=OPS,arms=arms,plain=ranges,off=clean,profiled=active,
                history={name:{str(j):mixed(half,alone,j) for j in range(16)}
                         for name,alone in [('all',False),('off',True)]},qualification=None)
def verify(folder,expected=None):
    res=summary(source(folder))
    if expected is None: expected=json.loads((HERE/'capacity_ranges.json').read_bytes())
    check(json.dumps(res,sort_keys=True)==json.dumps(expected,sort_keys=True),'R78 summary')
    return res
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('release',type=Path)
    p.add_argument('--emit',action='store_true')
    args=p.parse_args()
    if args.emit:print(json.dumps(summary(source(args.release)),sort_keys=True,separators=(',',':')))
    else:
        result=verify(args.release)
        print('R78 separation verified',result['history']['off']['0'],result['history']['all']['0'])
