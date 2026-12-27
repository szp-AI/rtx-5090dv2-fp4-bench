"""Small exhaustive fractional-window oracle and rejection controls."""
from pathlib import Path
from itertools import product
from copy import deepcopy
import sys,gzip,json
p=Path(__file__).resolve().parent
sys.path.insert(0,str(p))
from audit import plan_check,need
from intervals import sweep
def reject(fn):
    try:fn()
    except (ValueError,KeyError):return
    raise AssertionError('accepted a damaged record')
def brute(rows,goal):
    # Half a rate quantum admits strictly positive overlap at both endpoints,
    # even if the maximum length exceeds the interior by only 1/goal ns.
    scale=2*goal
    trace=[]
    for j,(width,n) in enumerate(rows):
        trace.extend([j]*(width*scale))
    best=0;fixed={};aligned=0
    for i,first in enumerate(trace):
        n=0
        for k in range(i,len(trace)):
            if k==i or trace[k]!=trace[k-1]:n+=rows[trace[k]][1]
            span=k+1-i
            if n*2>=span:
                best=max(best,span)
                if (i==0 or trace[i-1]!=first) and (k+1==len(trace) or trace[k+1]!=trace[k]):
                    aligned=max(aligned,span)
            if span%scale==0:
                w=span//scale
                fixed[w]=max(fixed.get(w,0),n)
    for w,value in fixed.items():
        t=sweep(rows,w,goal,1)
        need(t['outer_numerator']*2==best and t['longest_aligned_ns']*scale==aligned,'duration')
        need(t['window_work_bound']==value and bool(t['survivors'])==(value>=w*goal),'window')
    return len(fixed)
def main():
    count=0
    for size in range(1,4):
        for rows in product(((1,0),(1,2),(2,0),(2,1),(2,5)),repeat=size):
            for goal in (1,2,3):count+=brute(rows,goal)
    original=json.loads(gzip.decompress((p/'plan.json.gz').read_bytes()))
    plan_check(original)
    mutations=[lambda t:t.update(filtered=True),lambda t:t.update(device_capture=True),
        lambda t:t['rows'].pop('EATRB'),lambda t:t['rows'].update(EAHJQR=[2,2368]),
        lambda t:t['rows'].update(EAHJQGhjR=[2,2472]),lambda t:t['rows'].update(EAHJQGhjUR=[1,3536]),
        lambda t:t['info']['H'][3].remove('qmma'),lambda t:t['info']['R'].__setitem__(2,'instruction'),
        lambda t:t['rows']['EA'].__setitem__(1,999)]
    for f in mutations:
        x=deepcopy(original);f(x)
        reject(lambda:plan_check(x))
    for q in ([],[[0,2]],[[1,-1]],[[1,2.0]],[[1,True]]):reject(lambda:sweep(q,1))
    reject(lambda:sweep([[5,1]],6))
    print('Exhaustive checks',count,'negative controls',len(mutations)+6)
if __name__=='__main__':main()
