"""Can two shared barrier instants be reconciled by one shift per warp?
Offline counterfactual only. Reads the byte-verified R75 archive.
"""
from pathlib import Path
from itertools import combinations_with_replacement
from fractions import Fraction
import sys,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import marker_order as decoder,schedule_effect as source
from stream_protocol import need,encode,sha
LEVELS=[0,16,32,64,1024,16000,32000,64000,128000]
SCALE=[0,100,1000,2500,5000,7500,10000]

def joint(group,k=0):
    # A single additive constant is allowed for each warp's four readings.
    # All four readings may additionally move independently by at most p.
    inner=max(g[k+2]-g[k+1] for g in group)
    outer=min(g[k+3]-g[k] for g in group)
    need(0<inner and 0<outer,'positive work')
    gap=max(0,inner-outer)
    return (gap+3)//4,Fraction(gap,inner+outer)

def common(group):
    # No constant offsets. One p for all endpoints, independent motion.
    start=max(g[0] for g in group)
    end=min(g[3] for g in group)
    lower=max(0,(start-min(g[1] for g in group)+1)//2,
                (max(g[2] for g in group)-end+1)//2)
    for _,s,e,_,*rest in group:
        lower=max(lower,(max(s,start)-min(e,end))//2+1)
    return lower

def fit(group):
    need(all(g[0]<=g[1]<g[2]<=g[3] and g[4]<=g[5]<g[6]<=g[7] for g in group),'order')
    absolute=common(group)
    shift,rate=joint(group)
    cycle=joint(group,4)[0]
    need(0<=shift<=absolute,'nested models')
    return absolute,shift,rate,cycle

def tally(values,thresholds):
    # For small lists there are ties. Tests use strict exceedance.
    return [sum(v>q for v in values) for q in thresholds]

def batch(blocks):
    fixed,shift,rates,cycle=map(list,zip(*(fit(g) for g in blocks)))
    worst=max(rates)
    return dict(blocks=len(fixed),common_ns=max(fixed),with_shift_ns=max(shift),
        with_shift_cycles=max(cycle),bad_cycles=sum(k>0 for k in cycle),
        bad_both=sum(x>0 and y>0 for x,y in zip(shift,cycle)),
        common_above=tally(fixed,LEVELS),shift_above=tally(shift,LEVELS),
        rate_above=tally(rates,[Fraction(m,1000000) for m in SCALE]),
        rate=[worst.numerator,worst.denominator])

def merge(cases):
    need(len(cases)==48,'replicates')
    out={key:sum(r[key] for r in cases) for key in ['blocks','bad_cycles','bad_both']}
    for name in ['common_above','shift_above','rate_above']:
        out[name]=list(map(sum,zip(*(r[name] for r in cases),strict=True)))
    for key in ['common_ns','with_shift_ns','with_shift_cycles']:
        x=sorted(c[key] for c in cases)
        out[key]=[x[0],x[23],x[24],x[-1]]
    p=sorted(Fraction(*r['rate']) for r in cases)
    out['rate_low_high']=[[v.numerator,v.denominator] for v in (p[0],p[-1])]
    out['affected']=sum(x['with_shift_ns']>0 for x in cases)
    out['per_launch']=cases
    return out

def replay(folder):
    doc,report=source.extract(folder)
    need(doc['complete'] and report['source']==source.SOURCE and report['timing_eligible'] is True
         and len(doc['rows'])==600,'source')
    out={k:[] for k in ('b2','b4')}
    for r in doc['rows'][24:]:
        tag=r['tag']
        if tag not in out:continue
        w=int(tag[1])
        need(r['mode']==3 and r['phase']=='measure' and r['warps']==w,'synchronized only')
        _,rows=decoder.records(r['markers'],w)
        out[tag].append(batch([rows[i:i+w] for i in range(0,len(rows),w)]))
    return dict(schema='shared-barrier-span-1',capture=source.SOURCE,levels_ns=LEVELS,
                ppm=SCALE,by_tag={k:merge(v) for k,v in out.items()},
                assumption='two shared instants inside the two recorded brackets',
                measured_wait_ns=None,new_device_runs=0,throughput=None)

def enumerate_small():
    # Enumerate actual entry and exit instants. In the shift model the
    # second warp can be translated, so only the difference must agree.
    words=[t for t in combinations_with_replacement(range(6),4) if t[1]<t[2]]
    def points(q,p):
        x,s,e,y=q
        return {(i,j) for i in range(x-p,s+p+1) for j in range(e-p,y+p+1) if
                i<j and max(i,s-p)<min(j,e+p)}
    sets={(q,p):points(q,p) for q in words for p in range(5)}
    spans={k:{b-a for a,b in v} for k,v in sets.items()}
    n=0
    for g in combinations_with_replacement(words,2):
        x,y=g
        expected=[next(p for p in range(5) if v[x,p]&v[y,p]) for v in (sets,spans)]
        need(expected==[common(g),joint(g)[0]],'enumerated clocks')
        n+=1
    return n

def main(args):
    need(len(args)==2 and args[0] in ('--write','--verify'),'usage')
    d=replay(args[1])
    b=encode(d)+b'\n'
    target=HERE/'barrier_fit.json'
    if args[0]=='--write':
        with target.open('xb') as f:f.write(b)
    need(target.read_bytes()==b,'archive replay')
    print('R75, unordered pairs enumerated',enumerate_small(),'verified',sha(b))
if __name__=='__main__':main(sys.argv[1:])
