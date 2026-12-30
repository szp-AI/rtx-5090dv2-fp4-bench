"""Reproduce the additive split check and inject a position-only delay."""
from itertools import combinations
from pathlib import Path
from fractions import Fraction
import math
import json
import sys
from sympy import Matrix
sys.path.insert(0,str(Path(__file__).resolve().parent))
import split82 as m


def check(report):
    arms=report['order']
    m.need(len(arms)==216 and report['device_run'] is False,'plan')
    labels=[m.NEW.index(x) for x in arms]
    for j in range(36):
        for start in (0,3):
            block={labels[36*i+j] for i in range(start,start+3)}
            m.need(block in ({0,2,5},{1,3,4}),'position class')
    # A position mask fixed within each split. The two split masks are complements.
    delay=[300000*int(labels[108*(k//108)+k%36] in (1,3,4)) for k in range(216)]
    def time(k,inject=False):
        x,j=divmod(k,36)
        hist=6*labels[k-2]+labels[k-1]
        return 31000000+1000*x+delay[k]+(hist-17)*20000+300000*int(inject and arms[k] in (0,21))

    m.need(len(report['weights'])==24,'weights')
    norms=[]
    for entry in report['weights']:
        idx=entry['launch_index']
        m.need(len(idx)==(36 if entry['within_row'] else 48),'cut')
        w=[Fraction(n,entry['denominator']) for n in entry['numerators']]
        for inject in (False,True):
            observed=sum(c*time(k,inject) for c,k in zip(w,idx,strict=True))
            m.need(observed==300000*int(inject),'signal recovery')
        norms.append((entry['within_row'],sum(v*v for v in w),sum(map(abs,w))))
    print('Absolute-position worst L2 and L1 by cut',
          [(cut,math.sqrt(max(v for c,v,_ in norms if c==cut)),
            str(max(v for c,_,v in norms if c==cut))) for cut in (False,True)])

    # Independent smaller model with separate row and slot, not their interaction.
    scores={}
    for g in combinations(range(6),3):
        for d in (0,1):
            idx=[36*i+18*d+j for i in g for j in range(2,18)]
            rows=[(k//36,(k%18)//6,k%6,tuple(labels[k-2:k]),labels[k]) for k in idx]
            a=Matrix([[int(x==z) for x in col] for col in zip(*rows) for z in sorted(set(col))]).T
            cert=m.solve(a)
            m.need(len(m.available(cert))==15,'additive effects')
            for order in [m.OLD,m.NEW]:
                for pair in m.TARGETS[:2]:
                    i,j=map(order.index,pair)
                    (den,num),_=cert[m.PAIRS.index((i,j))]
                    w=[Fraction(int(n),int(den)) for n in num]
                    scores[g,d,tuple(order),pair]=sum(v*v for v in w)
                    if g in [(0,1,2),(3,4,5)]:
                        expected=300000 if order==m.OLD else 0
                        m.need(sum(c*time(k) for c,k in zip(w,idx,strict=True))==expected,'position test')
    for order in [m.OLD,m.NEW]:
        def worst(g):
            return max(v for (h,d,e,p),v in scores.items() if e==tuple(order)
                       and (g==h or set(g).isdisjoint(h)))
        results=sorted((worst(g),g) for g in combinations(range(6),3) if 0 in g)
        print(order,'additive worst L2',math.sqrt(results[0][0]),results[0][1])
        m.need(results[0][1]==(0,1,2) and results[0][0]<results[1][0],'split optimum')
    print('Synthetic effects only. No device data.')


if __name__=='__main__':
    check(json.loads(Path(sys.argv[1]).read_bytes()))
