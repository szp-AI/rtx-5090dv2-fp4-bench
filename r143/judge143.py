"""The quartet is the unit of work. Count the common interval once, including both streams."""
from fractions import Fraction as F
from collections import defaultdict
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan143 as p
from plan143 import need,HOLD,HIGH,K,MS,NOM,VOTE,COUNT
def result(row):
    need(type(row) is list and len(row)==6,'score row')
    phase,i,tag,w,h,t=row
    need(type(i) is int and all(type(x) is int and 0<x<1400000000 for x in (w,h,t))
         and w>=h and t<1200000000,'clock value')
    return phase,i,tag
def score_rows(rows):
    return [[v[k] for k in ('phase','index','tag',*MS)] for v in rows]
def shortlist(data):
    need(len(data)==NOM,'nomination size')
    for row,pat in zip(data,p.initial(),strict=True):
        need(result(row)==pat,'initial order')
    totals={t:[sum(x[j] for x in data if x[0]=='qualify' and x[2]==t) for j in range(3,6)] for t in p.TAGS}
    # One candidate chosen before examining any holdout. Ties follow the frozen order.
    def rank(k):return max(totals['P/'+k]),sum(totals['P/'+k]),HIGH.index(k)
    return min(HIGH,key=rank),totals
def mean(rows,j):return F(sum(r[j] for r in rows),len(rows))
def fraction(x):return [str(x.numerator),str(x.denominator)]
def enough(dual,base):
    return dual*23117824*1000<K*10000 and dual*102244<base*100000
def compare(stable,draw,rival,parallel):
    hist=[];wins=[0]*3;strata=[];raw=[]
    for i in HOLD:
        s=[stable[i,t] for t in (rival,parallel)]
        d=[draw[i,rival,t] for t in (rival,parallel)]
        need(all(len(g)==8 for g in s) and sum(map(len,d))==16,'pair counts')
        # No inferred resampling. An empty arm prevents promotion.
        raw.append([i,*[[len(a),*[sum(row[j] for row in a) for j in range(3)]] for a in s+d]])
        by_clock=[]
        for j in range(3):
            a,b=(mean(g,j) for g in s)
            for which,g in enumerate(d):
                wins[j]+=sum(int(2*x[j]<a+b)==which for x in g)
            c,e=(mean(g,j) if g else None for g in d)
            by_clock.append((a,b,c,e))
        hist.append(by_clock)
        if all(e is not None and c is not None and a-b>=2600000 and c-e>=2600000 for a,b,c,e in by_clock):
            strata.append(i)
    full=all(c is not None and e is not None for v in hist for _,_,c,e in v)
    stats=[];speed=True
    if full:
        for j in range(3):
            sums=[sum(v[j][i] for v in hist)/6 for i in range(4)]
            a,b,c,d=sums
            speed=bool(speed and enough(b,a) and enough(d,c))
            stats.append(list(map(fraction,sums)))
    return dict(raw=raw,means=stats,complete=full,votes=wins,inputs=strata,
                acceptable=bool(full and speed and min(wins)>=64))
def evaluate(data,bits,valid):
    need(type(data) is list and len(data)==COUNT and type(valid) is bool,'population')
    winner,totals=shortlist(data[:NOM])
    fixed=defaultdict(list);draw=defaultdict(list)
    for row,pat in zip(data[NOM:VOTE],p.fixed(winner),strict=True):
        need(result(row)==pat,'fixed sequence')
        _,i,t=pat
        fixed[i,t].append(row[3:])
    need(type(bits) is list and len(bits)==COUNT-VOTE,'fresh choice count')
    for row,pair,bit in zip(data[VOTE:],p.votes(winner),bits,strict=True):
        want=p.choose(pair,bit)
        need(result(row)==want,'draw sequence')
        _,i,t=want
        draw[i,pair[1],t].append(row[3:])
    a,b,c,z=p.labels(winner)
    comparisons={t:compare(fixed,draw,t,z) for t in (a,b,c)}
    common=set(HOLD)
    for x in comparisons.values():common.intersection_update(x['inputs'])
    eligible=valid and len(common)>=5 and all(x['acceptable'] for x in comparisons.values())
    return dict(candidate=winner,qualification=totals,comparisons=comparisons,
        common=sorted(common),admissible=valid,eligible=eligible,
        independent_randomness_verified=False,duration_result=None)
