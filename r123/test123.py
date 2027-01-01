"""Check constrained tap3 lifts and reject coverage regressions that pass aggregate gates."""
import sys,itertools
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import analyse123 as a,perm123 as p,search119 as search
from perm123 import need
def gap(q):
    hits=sorted(j+12*((-p)%30) for j,p in enumerate(q))
    return max(b-a for a,b in zip(hits,hits[1:]+[hits[0]+360]))
def lift():
    count=0;allowed=[]
    for q in search.solve(10,13,3):
        seq=[(q[i%12]+i//12)%10 for i in range(125)]
        # Out of 10 residues, six are visited. Two consecutive missed residues give
        # three missing pairs in the original 30-strip space. Two such pairs in the
        # reduced space would already be worse than R112.
        edges=[]
        for j in range(120):
            missing=set(range(10))-{r*7%10 for r in seq[j:j+6]}
            need(len(missing)==4,'tap3 six')
            edges.append(sum((r+1)%10 in missing for r in missing))
        if max(edges)>1:continue
        count+=1
        # Lift each class to one of three table indices while preserving all slot gaps.
        choices=[]
        for j in range(6):
            pairs=[]
            for x,y in itertools.product(range(3),repeat=2):
                if j==0 and x:continue
                left,right=q[j]+10*x,q[j+6]+10*y
                u=j+12*((-left)%30);v=j+6+12*((-right)%30)
                if abs(abs(u-v)-180)<=18:pairs.append((left,right))
            choices.append(pairs)
        for perms in itertools.product(*choices):
            k=[a for a,b in perms]+[b for a,b in perms]
            allowed.append((sum(edges),gap(k),k))
    best=min(allowed)
    need((110,41,p.Q[3]) in allowed and best[:2]==(110,41),'tap3 search')
    print('Tap3 admissible phases',count,'lifts',len(allowed),'best criteria',best[:2])
def reject(fn,*v,reason=None):
    try:fn(*v)
    except ValueError as exc:
        if reason:need(str(exc)==reason,'wrong rejection')
        return
    raise AssertionError('accepted regression')
def negative():
    for k in [True,2,0.0,False,-1,4,7,'1',None]:reject(p.rotation,k,0)
    for n in [True,-1,2**53,1.0,'0',None]:reject(p.rotation,1,n)
    for m in (0,1,3,6):
        for i in (0,1,5,6,11,12,359,360,361,2**53-1):
            need(p.coordinates(m,i)==p.coordinates(m,i%360),'period')
    _,data=a.a.transfer(1)
    old=a.a.modes(1)
    fixed=old['fixed'][:360];previous=old['balanced'][:360]
    b=a.schedule(fixed,1,data);r=a.schedule(previous,1,data)
    for order in [fixed,previous,previous[:-1],previous+previous,[0]*360]:
        reject(a.gate,1,order,data,b,r)
    # This permutation catches 11,846 or more of 13,950, but loses some 7- and 8-step bursts.
    shifts=[14,16,19,21,12,11,8,7,4,2,0,29,26,25,22,15,17,18,20,13,10,9,6,5,3,1,28,27,24,23]
    probe=[13*shifts[i]%30 for i in previous]
    result=a.bursts(probe,data)
    need(result['lo']==11846 and
        [i+1 for i,(x,y) in enumerate(zip(result['by_length'][0],b['bursts']['by_length'][0])) if x<y]==[7,8],
        'counterexample')
    reject(a.gate,1,probe,data,b,r,reason='duration regression')
    print('Rejected count-only, legacy and malformed schedules')
if __name__=='__main__':lift();negative()
