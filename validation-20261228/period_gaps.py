"""Optional sensitivity of the display comparison to missing PDH readings only.
Use solely after fixed eligibility gates, never to fill an interval or change
a credited receipt. Units are H/s. Exact rational differences are strings.
"""
from pathlib import Path
from fractions import Fraction as F
from itertools import accumulate
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import side_pairs as sp
def gap(low,nl,high,nh,missing):
    sp.need(type(nl)is int and nl>0 and type(nh)is int and nh>0)
    seq=sorted(missing)
    sp.need(all(type(x)is int and x>0 for x in [low,high,*seq]))
    def txt(r):return [str(r.numerator),r.denominator]
    a=[0,*accumulate(seq)]
    b=[0,*accumulate(reversed(seq))]
    def endpoint(left,right,choose):
        n=len(seq);best=None
        # Fix the two counts. By exchanging any out-of-order assignment,
        # the extremes place the opposite tails in the two groups.
        for i in range(n+1):
            x=F(low+left[i],nl+i)
            for j in range(n+1-i):
                z=x-F(high+right[j],nh+j)
                if best is None or choose(z,best[0]):best=(z,i,j)
        v,i,j=best
        return [txt(v),i,j]
    return dict(observed=txt(F(low,nl)-F(high,nh)),
        minimum=endpoint(a,b,lambda x,y:x<y),maximum=endpoint(b,a,lambda x,y:x>y))
def count(samples,status,begin,first,summary,compare,consistent):
    sp.need(type(compare)is bool and type(consistent)is bool)
    states={r['n']:r for r in status}
    sp.need(len(states)==len(status))
    p=summary['periods']
    series=sp.boundaries(samples,p)
    missing=[]
    yes=bad=0;covered=0
    for i in range(p):
        x=states.get(first+i);y=states.get(first+i+1)
        if not sp.eligible(x,y,(begin+30*i)*sp.NS):continue
        covered+=1
        yes+=y['accepted']-x['accepted']
        bad+=y['invalid']-x['invalid']
        if not sp.usable([series.get(k)for k in range(i*6,i*6+7)]):missing.append(y['hps'])
    sp.need(covered==summary['valid']+len(missing) and len(missing)==summary['rejected']['counters'])
    out=dict(eligible=covered,missing=len(missing),status_unavailable=p-covered,
        eligible_deltas=None,unused_deltas=None,comparison=None)
    if consistent:
        used=[]
        for key in ['accepted','invalid']:
            values=[sum(summary[t][g][key]for g in sp.GROUPS)for t in 'AB']
            sp.need(values[0]==values[1])
            used.append(values[0])
        sp.need(yes>=used[0] and bad>=used[1])
        out.update(eligible_deltas=[yes,bad],unused_deltas=[yes-used[0],bad-used[1]])
    if compare:
        sp.need(summary['enough'] and consistent)
        out['comparison']={}
        for k in 'AB':
            a,b=summary[k]['low'],summary[k]['high']
            sp.need(min(a['periods'],b['periods'])>=10)
            out['comparison'][k]=gap(int(a['hps']),a['periods'],int(b['hps']),b['periods'],missing)
    return out
