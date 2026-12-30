"""Offline sensitivity of a fully executed R82 schedule to lost or abnormal
timing responses. Requires all launch identities. Never fills in an observed
time or decides a winner. Use a separate input for each timing clock.
"""
from pathlib import Path
from fractions import Fraction as F
from functools import lru_cache
import sys,json,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
import robust216 as r
from robust216 import need

def read_rows(doc):
    seq=r.expand()
    need(type(doc) is dict and set(doc)=={'format','records'} and doc['format']=='r82-response-216-1','schema')
    records=doc['records']
    need(type(records) is list and len(records)==216,'216 physical launches')
    values=[]
    for k,v in enumerate(records):
        need(type(v) is list and len(v)==5,'record')
        i,p,arm,ran,ns=v
        need(type(i) is type(p) is int and (i,p)==divmod(k,36) and ran is True,'continuity')
        expected=r.ARMS[int(seq[k])]
        need(type(arm) is type(expected) and arm==expected,'treatment label')
        need(ns is None or type(ns) is int and 0<ns<=2**53-1,'integer ns or null')
        values.append(ns)
    return seq,values

@lru_cache(maxsize=384)
def model(seq,pairs):
    if r.rank(r.reduce(seq,pairs))!=5:return None
    return r.weights(seq,pairs)

def estimate(seq,pairs,values):
    weights=model(seq,pairs)
    if weights is None:return None
    differences=[values[u]-values[v] for u,v in pairs]
    effects=[sum(x*y for x,y in zip(w,differences)) for w in weights]
    # First five contrasts are q0 minus each other treatment.
    beta=[F(0)]+[-v for v in effects[:5]]
    need(effects==[beta[i]-beta[j] for i,j in r.PAIRS],'contrast closure')
    remaining={}
    for (l,k),dy in zip(pairs,differences):
        offset=(l%18,k%18)
        remaining.setdefault(offset,[]).append(dy-beta[int(seq[l])]+beta[int(seq[k])])
    residual=[x-sum(xs,F(0))/len(xs) for xs in remaining.values() for x in xs]
    sizes=[2*sum(abs(a) for a in w) for w in weights]
    return effects,sizes,max(map(abs,residual))

def analyze(seq,vals,start,direction,strict,error_ns=None):
    need(error_ns is None or type(error_ns) is int and 0<=error_ns<2**53,'nonnegative error bound')
    pairs=r.paired(seq,start,direction,strict)
    kept=tuple((x,y) for x,y in pairs if vals[x] is not None and vals[y] is not None)
    all_slots=range(36*start+direction*18,36*(start+3))
    missing=[i for i in all_slots if (i%36)//18==direction and vals[i] is None]
    ans=dict(start=start,direction=direction,strict=strict,missing=missing,paired_count=len(kept),
        lost_pairs=len(pairs)-len(kept),identified=False,estimates=None)
    # Require the same order and histories. Missing timings only remove
    # equations using those numbers, never their labels in later histories.
    fit=estimate(seq,kept,vals)
    if fit is None:return ans
    ans['identified']=True
    ans['largest_absolute_residual_ns']=str(fit[2])
    fits=[fit];lost=[];exact=[]
    for j,p in enumerate(kept):
        q=estimate(seq,kept[:j]+kept[j+1:],vals)
        if q is None:lost.append(list(p));continue
        fits.append(q)
        if q[2]==0:exact.append((p,q[0]))
    ans['singular_if_also_dropped']=lost
    # A zero-residual statement is an exact model test, not a claim of
    # noisy outlier detection or attribution to a member of a pair.
    ans['perfect_after_exclusion']=[] if not fit[2] else [list(v[0]) for v in exact]
    ans['estimates']=[]
    for k in range(15):
        pts=[q[0][k] for q in fits]
        window=None
        if error_ns is not None and not lost:
            # If at most one additional paired observation is contaminated,
            # at least one fit uses only clean data. Each constituent original
            # time is assumed to have at most error_ns absolute deviation.
            l=min(q[0][k]-error_ns*q[1][k] for q in fits)
            h=max(q[0][k]+error_ns*q[1][k] for q in fits)
            window=[str(l),str(h)]
        ans['estimates'].append(dict(fitted_ns=str(pts[0]),
            leave_one_ns=None if lost else [str(min(pts)),str(max(pts))],conditional_ns=window))
    return ans

def score(doc,error_ns=None):
    seq,values=read_rows(doc)
    return dict(format='r82-sensitivity-216-1',error_assumption_ns=error_ns,
        comparisons=[[r.ARMS[i],r.ARMS[j]] for i,j in r.PAIRS],
        cases=[analyze(seq,values,g,d,h,error_ns) for g in (0,3) for d in (0,1) for h in (False,True)],
        throughput=None,decision=None)
def unique(pairs):
    data=dict(pairs);need(len(data)==len(pairs),'duplicate field')
    return data
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('timings',type=Path)
    a.add_argument('--error-ns',type=int)
    arg=a.parse_args()
    print(json.dumps(score(json.loads(arg.timings.read_bytes(),object_pairs_hook=unique),arg.error_ns),
        allow_nan=False,sort_keys=True,separators=(',',':')))
