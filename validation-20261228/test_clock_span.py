"""Tiny exhaustive cases for open left endpoints, coincident events and uncertainty."""
import sys,itertools
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from clock_span import UNIT as U,need,segments,locate,peak,shortest,span_bounds
def tests():
    failures=0
    def no(f,*args):
        nonlocal failures
        try:f(*args)
        except ValueError:failures+=1;return
        raise ValueError('expected an error')
    seq=[(6*U,4*U),(8*U,10*U)]
    trace=segments(seq,16)
    need(locate(4*U,trace)==(4*U,7*U,True),'ambiguous timestamp')
    need(locate(12*U,trace)==(12*U,13*U,False),'canceling steps')
    no(locate,8*U+U//2,trace)
    no(segments,[(2,5),(4,9)],16)
    no(segments,[(-1,3)],16)
    no(segments,[(3,18*U)],16)
    no(segments,[(1.0,3)],16)
    no(shortest,[(1,3)],0)
    no(shortest,[(1,3)],2)
    no(peak,[(1,3)],3,2)
    need(peak([(-5,0),(0,1),(1,5)],0,1)==1,'no tie duplication')
    need(peak([(-5,0),(0,0),(1,5)],0,0)==0,'exclusive end')
    domain=[(i,j) for j in range(5)for i in range(j+1)]
    count=0;maxima=0
    for group in itertools.combinations_with_replacement(domain,3):
        for n in range(1,len(group)+1):
            pairs=list(itertools.combinations(group,n))
            best=min(max(1,max(x for x,y in a)-min(y for x,y in a)+1)for a in pairs)
            same=min(max(y for x,y in a)-min(x for x,y in a)+1 for a in pairs)
            rep=span_bounds(group,n)
            need((best,same)==(rep['minimum_possible_ticks'],rep['fixed_subset_ticks']),'subset enumeration')
            count+=1
        for win in range(1,8):
            targets=list(range(-3,5))
            real=max(sum(x<=k+win and y>k for x,y in group)for k in targets)
            allreal=max(sum(y<=k+win and x>k for x,y in group)for k in targets)
            need(peak(((x-win,y)for x,y in group),-3,4)==real and
                 peak(((y-win,x)for x,y in group),-3,4)==allreal,'integer sweep')
            maxima+=1
    return [count,maxima,failures]
if __name__=='__main__':print('Exhaustive checks',tests())
