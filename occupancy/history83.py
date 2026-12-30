"""Offline eight-program timing controls. Does not import the device runner."""
from collections import Counter,defaultdict
from fractions import Fraction
from itertools import combinations,permutations
from pathlib import Path
import json,os,subprocess
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[k]='1'
import numpy as np

WIDTHS=(64,128,256)
TAGS=('q0','c8x64','m2l','m2h','m2e','m4l','m4h','m4e')
PAIRS=[(a,b) for a in range(2,8) for b in (0,1)]
INPUTS=set(range(6))
OPS=70093866270720


def need(ok,reason):
    if not ok:
        raise ValueError(reason)


def design():
    # Synthetic indices only. The final two warmup labels are 2 and 3.
    history=[2,3]
    blocks={}
    for i,order in enumerate(permutations(range(3))):
        for rank,h in enumerate(order):
            start=(i+3*h)%8
            step=1+2*((i+h)%4)
            seq=[]
            for row in range(8):
                for k in range(8):
                    shift=((k+1)//2)*(1 if k%2 else -1)
                    arm=(start+step*(row+shift))%8
                    seq.append((i,row,k,rank,arm,tuple(history[-2:])))
                    history.append(arm)
            need(len({(z[-1][-1],z[4]) for z in seq if z[2]})==56,'adjacent coverage')
            blocks[i,WIDTHS[h]]=seq
    return blocks


def noise(blocks):
    # Deliberately adverse history function chosen from counts only.
    counts=defaultdict(Counter)
    rows=[z for (i,width),seq in blocks.items() if width==64 for z in seq]
    for *_,a,h in rows:
        counts[h][a]+=1
    need(len({(z[-1][0],z[4]) for z in rows if z[2]>=2})==32,'lag two')
    def us(h):
        c=counts[h]
        x=7*c[0]+3*c[1]-10*c[2]
        return 1000*((x>0)-(x<0))
    return us


def synthetic(blocks,delay):
    rows=[z for (i,w),seq in blocks.items() if w==64 for z in seq]
    tests=[]
    for base in (30600,30580,30570):
        def total(tag,col=None,v=None):
            return sum(base+delay(z[-1]) for z in rows if z[4]==tag and (col is None or z[col]!=v))
        x=total(2)
        for ref in (0,1):
            y=total(ref)
            wins=sum(x-total(2,0,i)<y-total(ref,0,i) for i in INPUTS)
            omit=min(Fraction(total(ref,col,j),total(2,col,j)) for col,n in enumerate((6,8,8,3)) for j in range(n))
            need(Fraction(y,x)>=Fraction('1.02244') and Fraction(OPS*48,x*10**6)>=Fraction('2311.7824')
                 and wins>=5 and omit>1,'numerical gate')
            tests.append([base,ref,x,y,wins,float(omit)])
    return tests


def cell(blocks,width,group,cut):
    return [r for i in sorted(group) for j,r in enumerate(blocks[i,width]) if (j%8 if cut else j)>=2]


def exact_rank(rows,missing=None):
    # Subtract within input/history. Residual edges join two absolute
    # positions; a spanning forest eliminates their offsets. Rank the cycles.
    first={}
    edges=defaultdict(list)
    for i,row,col,_,a,h in rows:
        j=8*row+col
        p,b=first.setdefault((i,h),(j,a))
        if p==j:
            continue
        v=tuple(int(a==k)-int(b==k) for k in range(1,8))
        edges[p].append((j,v))
        edges[j].append((p,tuple(-x for x in v)))
    seen={}
    pivots={}
    for start in edges:
        if start in seen:
            continue
        seen[start]=(0,)*7
        todo=[start]
        while todo:
            x=todo.pop()
            for y,delta in edges[x]:
                path=tuple(u+v for u,v in zip(seen[x],delta))
                if y not in seen:
                    seen[y]=path
                    todo.append(y)
                    continue
                z=[Fraction(a-b) for a,b in zip(path,seen[y])]
                for k in range(7):
                    if z[k]:
                        if k not in pivots:
                            pivots[k]=[v/z[k] for v in z]
                            break
                        z=[v-z[k]*u for v,u in zip(z,pivots[k])]
    if missing is not None:
        for a,b in PAIRS:
            v=[Fraction(int(a==k)-int(b==k)) for k in range(1,8)]
            for k in sorted(pivots):
                v=[x-v[k]*y for x,y in zip(v,pivots[k])]
            if any(v):
                missing.append([a,b])
    return len(pivots)


def weights(rows,delay):
    cols=defaultdict(lambda:np.zeros(len(rows)))
    for j,(i,r,c,_,arm,h) in enumerate(rows):
        for key in [('position',r,c),('history',i,h),('arm',arm)]:
            cols[key][j]=1
    x=np.stack(list(cols.values()))
    targets=np.zeros((len(PAIRS),len(rows)))
    rhs=np.zeros((len(cols),len(PAIRS)))
    for l,(arm,ref) in enumerate(PAIRS):
        rhs[list(cols).index(('arm',arm)),l]=-1
        rhs[list(cols).index(('arm',ref)),l]=1
    targets[:]=np.linalg.lstsq(x,rhs,rcond=1e-11)[0].T
    need(abs(x@targets.T-rhs).max()<1e-8,'weights')
    for injection in (0,300):
        # A separate synthetic response for each arm. Units are microseconds.
        for w,(arm,ref) in zip(targets,PAIRS):
            y=[30600+delay(h)+i*(8*h[0]+h[1])+3*(8*r+c)-injection*(a==arm)
               for i,r,c,_,a,h in rows]
            need(abs(w@y-injection)<1e-6,'recovery')
    return targets


def run():
    blocks=design()
    delay=noise(blocks)
    tests=synthetic(blocks,delay)
    layouts=[]
    scores=[]
    selected=[]
    fragile=[]
    for g in combinations(range(6),3):
        if g[0]!=0:
            continue
        cells=[(sorted(side),w) for side in (set(g),INPUTS-set(g)) for w in WIDTHS]
        ranks=[[exact_rank(cell(blocks,w,side,cut)) for side,w in cells] for cut in (False,True)]
        layouts.append([g,ranks])
        need(min(ranks[1])<7,'row-only split')
        if min(ranks[0])!=7:
            continue
        limits=[]
        for side,w in cells:
            rows=cell(blocks,w,side,False)
            v=weights(rows,delay)
            limits.append(float(np.linalg.norm(v,axis=1).max()))
            if g==(0,1,3):
                selected.append([side,w,v.tolist()])
                for j,(i,r,c,*_) in enumerate(rows):
                    if exact_rank(rows[:j]+rows[j+1:])<7:
                        missing=[]
                        need(exact_rank(rows[:j]+rows[j+1:],missing)==6 and len(missing)==8,'lost contrasts')
                        fragile.append([i+1,w,8*r+c+1,missing])
        scores.append([max(limits),g])
    scores.sort()
    need(len(scores)==4 and scores[0][1]==(0,1,3),'selected split')
    need([q[:3] for q in fragile]==[[2,256,15],[2,256,34],[5,64,15],[5,64,34]],'single-response check')
    packet=json.dumps([layouts,tests,selected,fragile],separators=(',',':')).encode()
    result=subprocess.check_output(['node',Path(__file__).with_suffix('.cjs')],input=packet,timeout=90)
    need(json.loads(result)==[120,6,72,1116],'independent check')
    return dict(device_run=False,synthetic_us=tests,ranks=layouts,worst_norms=scores,
                fragile=fragile,contrasts=[[TAGS[b],TAGS[a]] for a,b in PAIRS],weights=selected)


if __name__=='__main__':
    print(json.dumps(run(),separators=(',',':')))
