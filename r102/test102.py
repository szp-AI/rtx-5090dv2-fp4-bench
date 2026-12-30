"""Compare the shift conditions and heap against exhaustive finite matchings."""
from pathlib import Path
from itertools import product,combinations,combinations_with_replacement,permutations
from collections import Counter
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import match102 as m,tight102 as t
from match102 import need

def brute(rows,edges,amount,unit,lo,hi):
    # Enumerate the matching of individual instruction units to slots.
    slots=tuple(i for i,w in enumerate(amount) for _ in range(w))
    source=tuple(j for j in range(len(rows)) for _ in range(unit))
    choices=set(permutations(source))
    for js in choices:
        if all(rows[j][0]+hi<=edges[i+1] and rows[j][1]+lo>=edges[i] for i,j in zip(slots,js,strict=True)):
            return True
    return False
def tiny():
    bins=[0,2,4,6];stats=Counter();examples=[]
    for rows in combinations_with_replacement(list(combinations(range(4),2)),3):
        for unit in (1,2):
            for a in range(unit*3+1):
                for b in range(unit*3-a+1):
                    v=[a,b,unit*3-a-b]
                    plan=m.fit(rows,bins,v,unit)
                    low,high=plan['open_ns']
                    good=low<high and brute(rows,bins,v,unit,low,high)
                    need((plan['allocation'] is not None)==good,'matching')
                    stats['matched' if good else 'empty' if low>=high else 'unresolved']+=1
                    for j in range(-4,7):
                        # If the shift is anywhere in this unit cell the graph
                        # is unchanged because all breakpoints are integral.
                        ok=m.assign(rows,bins,v,unit,j,j+1) is not None
                        if ok:need(low<=j<high,'strict containment')
                        if low<=j<high and good:need(ok,'universal solution')
                        stats['cells']+=1
                    examples.append([list(rows),v,unit,low,high,good])
    # An alternating edge demand can require the same long job twice.
    parts=[(0,3),(1,2)]
    edges=[0,1,2,3];v=[1,0,1]
    q=m.fit(parts,edges,v,1)
    need(q['open_ns'][0]<0<q['open_ns'][1] and q['allocation'] is None,'prefixes alone')
    need(m.assign(parts,edges,v,1,0,1) is not None,'shift can alter adjacency')
    return dict(stats),examples
def damage():
    cases=0
    def reject(fn,*args):
        nonlocal cases
        try:fn(*args)
        except (AssertionError,ValueError,TypeError,IndexError):cases+=1;return
        raise AssertionError('accepted modified data')
    for tag,j,p,e,v,start in t.rows():
        x=m.prefix(p,e,v,t.b.unit)
        lo,hi=x['open_ns'];s=m.assign(p,e,v,t.b.unit,lo,hi)
        for k in [0,1,len(s)//2,len(s)-1]:
            for a in range(3):
                for value in [-1,True,2**30]:
                    y=s.copy();old=list(y[k]);old[a]=value;y[k]=old
                    reject(m.audit,p,e,v,t.b.unit,lo,hi,y)
        reject(m.audit,p,e,v,t.b.unit,lo,hi,s[:-1])
        reject(m.audit,p,e,v,t.b.unit,lo,hi,[s[0]]+s)
        reject(m.audit,p,e,v,t.b.unit,lo-1,hi,s)
        reject(m.audit,p,e,v,t.b.unit,lo,hi+1,s)
        bad=list(e);bad[1]=bad[0];reject(m.prefix,p,bad,v,t.b.unit)
        bad=list(v);bad[-1]+=1;reject(m.prefix,p,e,bad,t.b.unit)
        bad=list(v);bad[8]=True;reject(m.prefix,p,e,bad,t.b.unit)
    return cases
if __name__=='__main__':
    stats,examples=tiny()
    if sys.argv[1:]==['--pipe']:print(t.enc(examples).decode())
    else:
        need(not sys.argv[1:],'arguments')
        print('Toy matchings',stats,'mutations rejected',damage())