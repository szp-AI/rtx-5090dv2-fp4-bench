"""Finite subset oracles for switch224. No network or device access."""
import sys,itertools as it,math,copy,gzip,json
from fractions import Fraction as Q
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import switch224 as sw
from switch224 import need
def reject(f):
    try:f()
    except (ValueError,IndexError,KeyError,TypeError):return 1
    raise ValueError('bad example not rejected')
def groups():
    cases=0
    for m,n in it.product(range(1,5),repeat=2):
        for a in it.combinations_with_replacement(range(1,4),m):
            for b in it.combinations_with_replacement(range(1,4),n):
                c=min(len(a),len(b))
                val=[sum(y)-sum(x) for x in it.combinations(a,c) for y in it.combinations(b,c)]
                mu=Q(sum(val),10*len(val)*c)
                z=sw.groups([[0,x] for x in a],[[0,y] for y in b],(0,))
                need(z==dict(min_tenths=min(val),max_tenths=max(val),cells=1,used=c,mean=sw.frac(mu)),'subset oracle')
                cases+=1
    need(sw.groups([[1,0]],[[2,1]],(1,)) is None,'no support')
    return cases
def probability():
    n=0
    for a,b in it.product(range(11),repeat=2):
        total=a+b
        count=sum(math.comb(total,k) for k in range(total+1) if abs(2*k-total)>=abs(a-b))
        need(sw.prob(a,b)==int(Q(count*10**9,1<<total)+Q(1,2)),'conditional arithmetic');n+=1
    return n
def source(doc):
    ref=sw.check(sw.build(doc))
    need(ref==json.loads((sw.ROOT/'switch224.json').read_bytes()),'source')
    count=0
    def test(f):
        x=copy.deepcopy(doc);f(x)
        if sw.build(x)==ref:raise RuntimeError('tampering not detected')
        raise ValueError('data changed')
    def p(x):return next(v for v in x['parts'] if v['version']=='2.24.0')
    for f in [lambda x:x.update(unit=1),lambda x:p(x).update(version='2.23.0'),
        lambda x:p(x)['reports'][3].__setitem__(1,870),lambda x:p(x)['reports'][5].__setitem__(7,14001),
        lambda x:p(x)['reports'][0].__setitem__(2,10**6),lambda x:p(x)['reports'].pop(4),
        lambda x:p(x)['outcomes'].pop(1),lambda x:p(x).update(first=p(x)['first']+1),
        lambda x:p(x)['reports'][130].__setitem__(8,1),
        lambda x:p(x)['reports'][180].__setitem__(6,0),lambda x:p(x)['reports'][340].__setitem__(9,10)]:
        count+=reject(lambda:test(f))
    return count
if __name__=='__main__':
    print('Checked',groups(),'subset comparisons and',probability(),'small probability cases')
    if len(sys.argv)>1:print('Caught',source(json.loads(gzip.decompress(Path(sys.argv[1]).read_bytes()))),'modified inputs')
