"""Compare every possible endpoint with the optimized extremum solver."""
from pathlib import Path
from itertools import product
from fractions import Fraction
import sys,json,unittest,random
sys.path.insert(0,str(Path(__file__).resolve().parent))
import sustained_bands as band
def fixtures():
    for n in range(1,7):
        for bins in product(range(3),repeat=n):
            yield [t for t,c in enumerate(bins,1) for _ in range(c)],n
    rng=random.Random(694211)
    for i in range(196):
        n=rng.randrange(7,18)
        yield sorted(rng.randint(1,n) for _ in range(i%32)),n
def test(times,end):
    result=band.solve(times,end,range(1,end+1))
    by_width={}
    for a in range(end):
        for b in range(a+1,end+1):
            n=sum(a<t<=b for t in times)
            by_width.setdefault(b-a,set()).add((n,b-a))
    allowed=set()
    for w in reversed(range(1,end+1)):
        allowed.update(by_width[w])
        actual=result[str(w)]
        values=[Fraction(*q) for q in allowed]
        if any(tuple(v) not in allowed for v in actual) or [Fraction(*k) for k in actual]!=[min(values),max(values)]:
            raise AssertionError((times,end,w,actual))
    return result
class Intervals(unittest.TestCase):
    def test_integer(self):
        for ts,n in fixtures():test(ts,n)
    def test_limits(self):
        v=1800*10**9
        data=[1,v//2,v//2+1,v]
        a=band.solve(data,v,[1,v-2,v-1,v])
        self.assertEqual(a[str(v)],[[4,v],[4,v]])
        self.assertEqual(a[str(v-2)][0],[2,v-2])
    def test_invalid(self):
        for ts,T in [([0],2),([2,1],2),([1,4],3),([True],2),([2.0],2),([],0)]:
            self.assertRaises(ValueError,band.states,ts,T)
        for w in [0,False,3,1.1]:
            self.assertRaises(ValueError,band.solve,[1],2,[w])
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:
        print(json.dumps([[ts,n,test(ts,n)] for ts,n in fixtures()],separators=(',',':')))
    else:unittest.main()
