"""All nonempty subsets for small synthetic sorted timestamp bands."""
from pathlib import Path
from itertools import combinations,combinations_with_replacement
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from receipt_resolution import longest,valid

def brute(l,r,work,per):
    for k in range(len(l),0,-1):
        for ix in combinations(range(len(l)),k):
            if (max(r[t]for t in ix)-min(l[t]for t in ix))*per<k*work:return k
    return 0

def rows():
    for n in range(5):
        options=list(combinations_with_replacement(range(5),n))
        for l in options:
            for r in options:
                if any(x>y for x,y in zip(l,r)):continue
                valid(list(zip(l,r)))
                for work,per in [(1,1),(1,2),(2,3),(4,1)]:
                    for x,y in ((l,r),(r,l)):
                        expected=brute(x,y,work,per)
                        if longest(x,y,work,per)!=expected:raise ValueError('subset')
                        yield [x,y,work,per,expected]

def verify():
    for f in [lambda:longest([3],[2,4]),lambda:longest([1,0],[2,3]),lambda:longest([0.7],[1]),
              lambda:longest([True],[1]),lambda:longest([1],[1],1,0),lambda:valid([(3,2)]),
              lambda:valid([(0,3),(1,2)])]:
        try:f()
        except ValueError:continue
        raise ValueError('guard')
    if longest([0,44],[1,45])!=2 or longest([0],[1],1,1)!=0:raise ValueError('strict timing')
    total=0
    for x in rows():
        total+=1
        if sys.argv[1:]==['--fixtures']:print(json.dumps(x,separators=(',',':')))
    if not sys.argv[1:]:print(total,'subset fixtures and 7 guards')
if __name__=='__main__':verify()
