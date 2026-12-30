"""Tiny histories: enumerate every distinct window state on a finer time lattice."""
from itertools import product
from pathlib import Path
from hashlib import sha256
from copy import deepcopy
import sys,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import pm_bands as q

def brute():
    cases=bytearray()
    for widths in product((1,2),repeat=3):
        for ns in product((0,1,2),repeat=3):
            if not sum(ns):
                continue
            grid=list(zip(widths,ns))+[(11,0)]
            t,n,g=q.prefix(grid)
            edges=[j*8 for j in t]
            points=tuple((edges[i],edges[i+1],ns[i])for i in range(3)if ns[i])
            z=[q.bands(grid,free,outer,3,2) for free in (False,True) for outer in (False,True)]
            for d4 in range(1,38):
                # Durations in quarters, endpoints in eighths. Changes only at
                # quarter ticks. Midpoints cover both sides of every strict endpoint.
                d=2*d4
                first_complete=sum(k for a,b,k in points if b<=points[0][0]+d)
                first_touched=sum(k for a,b,k in points if a<points[0][1]-1+d)
                full=touched=0
                for s in range(0,edges[-1]-d+1):
                    full=max(full,sum(k for a,b,k in points if s<=a and b<=s+d))
                    touched=max(touched,sum(k for a,b,k in points if a<s+d and s<b))
                numbers=[first_complete,first_touched,full,touched]
                result=0
                for mask,(pairs,amt) in enumerate(zip(z,numbers)):
                    reaches=6*amt>=d4
                    inside=any(2*lo+(mask%2)<=d4<=2*hi for lo,hi in pairs)
                    q.need(reaches==inside,'band endpoint')
                    result|=int(inside)<<mask
                if d4%4==0:
                    got=q.ranks(grid,d4//4,3,2)
                    q.need(got['begin']==numbers[:2] and got['free_max']==touched,'ranks')
                cases.append(result)
    return len(cases),sha256(cases).hexdigest()

def negative(doc):
    paths=[('ref',),('version',),('operations',0),('device',),('qualified',),('gap',3),('gap',0),
           ('possible_outer',1,1),('edge','inside_ns'),('edge','outside_ns'),
           ('edge','certainly_outside',0),('edge','outside_at_most'),('edge','inside_at_least'),
           ('edge','inner'),('records',0,'queries',0,'k'),('records',1,'queries',1,'start_bins',0),
           ('records',2,'twice_slack',0),('records',0,'queries',1,'d')]
    for p in paths:
        other=deepcopy(doc)
        at=other
        for key in p[:-1]:
            at=at[key]
        old=at[p[-1]]
        at[p[-1]]=old+1 if type(old)is int else 'other'
        try:
            q.verify(other)
        except ValueError:
            pass
        else:
            raise RuntimeError(p)
    return len(paths)
if __name__=='__main__':
    doc=json.loads((HERE/'pm_bands.json').read_bytes())
    print(brute(),negative(doc))
