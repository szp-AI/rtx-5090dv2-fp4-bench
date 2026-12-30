"""Compare every integer endpoint on tiny examples, including duplicate completions."""
from pathlib import Path
import sys,itertools,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import joint_energy as j
from fractions import Fraction
def direct(done,samples,end):
    out=[]
    for t in range(end+1):
        before=max(e for a,b,e in samples if b<=t)
        after=min(e for a,b,e in samples if a>=t)
        out.append([sum(v<=t for v in done),before,after])
    return out
def tiny():
    tests=0
    for done in itertools.combinations_with_replacement(range(1,9),3):
        for samples in [[(-2,-1,0),(0,0,2),(2,2,7),(4,4,10),(6,6,15),(8,8,17),(9,10,18)],
             [(-3,-2,1),(-1,0,3),(1,2,6),(3,4,8),(5,6,9),(7,7,12),(8,9,15)],
             [(-1,0,1),(1,1,2),(2,3,4),(4,4,7),(5,5,10),(6,7,11),(8,8,16)]]:
            seq=direct(done,samples,8);tab=j.states(list(done),samples,8)
            for limit in range(1,9):
                allcases=[]
                for a in range(9-limit):
                    for b in range(a+limit,9):
                        n,l,h=seq[a];m,r,t=seq[b]
                        allcases.append([m-n,r-h,t-l,b-a])
                for upper in [False,True]:
                    k=1 if upper else 2
                    try:w=j.best(tab,limit,upper)
                    except ValueError:
                        j.need(min(x[k] for x in allcases)<=0,'lost interval')
                    else:
                        j.need(min(x[k]for x in allcases)>0 and w in allcases,'visible witness')
                        j.need(Fraction(w[0],w[k])==max(Fraction(x[0],x[k])for x in allcases),'ratio')
                        for a,b in ((1,5),(1,2),(2,3),(1,1),(3,1)):
                            eligible=[x for x in allcases if b*x[0]>=a*x[k]]
                            r=j.longest(tab,limit,upper,a,b)
                            if not eligible:j.need(r is None,'spurious interval')
                            else:j.need(r in eligible and r[-1]==max(x[-1] for x in eligible),'longest')
                    tests+=1
    j.need(tests==5760,'case count')
    return tests
def negative(doc):
    hits=0
    for path,new in [(['watts'],401),(['goal'],3000),(['new_runs'],1),(['qualified'],True),
        (['runs','immediate','crossing',0],[1,2,3,4]),(['runs','deferred','crossing',1,3],10**10),
        (['runs','deferred','total',0],58943),(['runs','immediate','rows',0,0],2),
        (['runs','immediate','rows',1,1,1],-1),(['runs','deferred','rows',3,2,0],0),
        (['runs','immediate','rows',0,2,3],999999999),(['runs','deferred','rows',1,2,1],1)]:
        q=copy.deepcopy(doc);v=q
        for k in path[:-1]:v=v[k]
        v[path[-1]]=new
        try:j.verify(q)
        except ValueError:hits+=1
        else:raise AssertionError(path)
    return hits
if __name__=='__main__':print('Exhaustive bounds and rejected changes',tiny(),negative(j.read(Path(__file__).resolve().with_name('joint_energy.json'))))
