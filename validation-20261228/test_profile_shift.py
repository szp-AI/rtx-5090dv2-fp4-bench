"""Public controls for multiset changes, unordered version matches and rounding."""
from pathlib import Path
from itertools import combinations_with_replacement
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from profile_shift import delta,companion,s,ok

def row(x):
    return ['2.2'+str(2+x%3)+'.0',300,293,2800+x,x%2,2200,None,7001,None,None]
def all_tests():
    sample=[row(i) for i in range(4)]
    variants=[z for size in range(5)for z in combinations_with_replacement(range(4),size)]
    changes=[]
    for a in variants:
        for b in variants:
            shared=sum(min(a.count(i),b.count(i))for i in range(4))
            v=[shared,len(a)-shared,len(b)-shared]
            ok(delta([sample[i]for i in a],[sample[i]for i in b])==v,'multiset')
            changes.append([a,b,v])
    matches=[]
    for k in variants:
        rows=[sample[i]for i in k]
        got=companion(rows)
        ok(bool(got)==(len(k)==3 and len(set(i%3 for i in k))==3),'one per family')
        matches.append([k,got,s.summary(rows)])
    for j in (1,5,6,7,8,9):
        sel=[row(i)for i in range(3)]
        sel[0][j]=(sel[0][j]or 0)+1
        ok(not companion(sel),'mismatched configuration')
    return [sample,changes,matches]
if __name__=='__main__':
    x=all_tests()
    if sys.argv[1:]==['--fixtures']:print(json.dumps(x,separators=(',',':')))
    else:print(len(x[1]),'multisets',len(x[2]),'cohorts and 6 field changes')
