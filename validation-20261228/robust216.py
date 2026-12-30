"""Pure, offline analysis of a 216-launch R82 screen. No device calls.
All coefficient and omission checks use integers or rational numbers.
"""
from pathlib import Path
from itertools import combinations
from collections import Counter,defaultdict
from fractions import Fraction as F
from math import lcm,gcd
import json,hashlib
ROOT=Path(__file__).resolve().parent
ARMS=['q0',0,21,10,2,23]
LABELS='012345'
PAIRS=list(combinations(range(6),2))
TEMPLATE='012345230451305124421503154032543210'
PLAN='012345 253104 304251 420513 135420 541032'.split()
REFERENCE=['012345 354102 120534 435021 201453 543210','210345 035412 421053 354201 142530 503124']
OLD=''.join(str((i+r)%6) for r in (0,1,2,5,4,3) for i in (0,1,5,2,4,3))
def need(q,description):
    if not q:raise ValueError(description)
def encode(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def digest(x):return hashlib.sha256(encode(x)).hexdigest()
def expand(table=PLAN,template=TEMPLATE):
    need(len(table)==6 and all(''.join(sorted(p))==LABELS for p in [*table,*zip(*table)]),'Latin table')
    seq=''.join(p[int(i)] for p in table for i in template)
    need(len(seq)==216 and all(a!=b for a,b in zip(seq,seq[2:])),'two-back conflict')
    for i in range(6):
        block=seq[i*36:i*36+36]
        rows=[block[j:j+6] for j in range(0,36,6)]
        need(block==block[::-1] and all(''.join(sorted(p))==LABELS for p in [*rows,*zip(*rows)]),'rows and mirror')
    need(all(len(set(seq[j::36]))==6 for j in range(36)),'input position')
    return seq
def coverage(seq,lag,size):
    c=Counter(u+seq[i+lag] for i,u in enumerate(seq[:-lag]) if i//size==(i+lag)//size)
    vals=[c[u+v] for u in LABELS for v in LABELS if u!=v]
    return [sum(bool(x) for x in vals),min(vals),max(vals),sum(c[u+u] for u in LABELS)]
def slots(start,direction,strict):
    return [i*36+direction*18+j for i in range(start,start+3) for j in range(2,18) if not strict or j%6>=2]

def paired(seq,start,direction,strict):
    # Group within input, preserving the order of the two predecessors.
    groups=defaultdict(list)
    for k in slots(start,direction,strict):groups[k//36,seq[k-2:k]].append(k)
    need(max(map(len,groups.values()))==2,'only singleton and double occurrences')
    keep=sorted([row for row in groups.values() if len(row)==2])
    need(len(keep)==(9 if strict else 15),'paired comparisons')
    offsets=Counter((u%18,v%18) for u,v in keep)
    need(set(offsets.values())=={3},'three inputs per absolute offset')
    return keep

def row(seq,p):
    # Reference treatment is q0. A unit contrast is +1 at the first label.
    u,v=p
    return [int(seq[u]==s)-int(seq[v]==s) for s in '12345']
def reduce(seq,keep):
    # Eliminate the unknown difference of absolute slot effects by subtracting
    # one available pair from every other pair at the same slot combination.
    first={};matrix=[]
    for p in keep:
        v=row(seq,p);k=tuple(j%18 for j in p)
        if k not in first:first[k]=v
        else:matrix.append([a-b for a,b in zip(v,first[k])])
    return matrix
def rank(matrix):
    # Fraction-free elimination. No tolerance and no normal equations here.
    rows=[r[:] for r in matrix]
    if not rows:return 0
    j=0
    for c in range(len(rows[0])):
        pivot=next((t for t in range(j,len(rows)) if rows[t][c]),None)
        if pivot is None:continue
        rows[j],rows[pivot]=rows[pivot],rows[j]
        v=rows[j];m=v[c]
        for t in range(j+1,len(rows)):
            h=rows[t];k=h[c]
            if k:
                u=[m*y-k*x for x,y in zip(v,h)]
                g=gcd(*u) or 1
                rows[t]=[a//g for a in u]
        j+=1
        if j==len(rows):break
    return j
def omissions(seq,pairs,strict):
    horizon=1 if strict else 3
    rows=[]
    for r in range(horizon+2):
        failures=[];n=0
        for idx in combinations(range(len(pairs)),r):
            design=reduce(seq,[p for k,p in enumerate(pairs) if k not in idx])
            n+=1
            if rank(design)!=5:failures.append(list(idx))
        need(bool(failures)==(r>horizon),'omission boundary')
        rows.append([r,n,len(failures),digest(failures)])
    return rows

def solve(matrix,nleft):
    # Gauss-Jordan on [A | B] for small exact certificates.
    a=[[F(x) for x in r] for r in matrix];piv=[]
    for j in range(nleft):
        i=len(piv)
        p=next((t for t in range(i,len(a)) if a[t][j]),None)
        if p is None:continue
        a[i],a[p]=a[p],a[i]
        u=a[i][j];a[i]=[v/u for v in a[i]]
        for t,w in enumerate(a):
            if t==i or not w[j]:continue
            c=w[j];a[t]=[x-c*y for x,y in zip(w,a[i])]
        piv.append(j)
    return a,piv
def design(seq,pairs):
    z=[tuple(i%18 for i in p) for p in pairs]
    return [row(seq,p)+[int(k==x) for k in sorted(set(z))] for p,x in zip(pairs,z)]
def weights(seq,pairs):
    # For each paired difference, two independent equal-variance responses
    # would give equal variance. No distributional premise is needed for rank.
    x=design(seq,pairs)
    c=list(zip(*x));n=len(c)
    system=[[sum(a*b for a,b in zip(u,v)) for v in c]+list(u) for u in c]
    result,piv=solve(system,n)
    need(len(piv)==n,'unidentified contrast')
    co=[[F(0)]*len(pairs)]+[r[n:] for r in result[:5]]
    return [[a-b for a,b in zip(co[i],co[j])] for i,j in PAIRS]
def integer(vec):
    d=lcm(*(v.denominator for v in vec))
    return [d,[int(v*d) for v in vec]]
def certificate(seq,pairs):
    w=weights(seq,pairs);mat=list(zip(*design(seq,pairs)))
    for (i,j),v in zip(PAIRS,w):
        actual=[sum(a*b for a,b in zip(v,col)) for col in mat]
        need(actual==[int(k==i)-int(k==j) for k in range(1,6)]+[0]*(len(mat)-5),'model cancellation')
    return [integer(z) for z in w]
def size(weights):
    return max(2*sum(t*t for t in row) for row in weights),max(abs(v) for row in weights for v in row)
def norms(seq,pairs):
    w=weights(seq,pairs)
    losses=[size(weights(seq,pairs[:k]+pairs[k+1:])) for k in range(len(pairs))]
    u,v=size(w)
    return [str(u),str(v),str(max(t for t,_ in losses)),str(max(t for _,t in losses))]

def legacy(table,position,strict):
    # An exact fit of one extra unit of time at one response, with the
    # original shared ordered-pair model. Observations are never device data.
    seq=expand(REFERENCE[table].split(),OLD)
    idx=slots(3,(position%36)//18,strict)
    need(position in idx,'spike index')
    p=sorted({seq[k-2:k] for k in idx});order=sorted({k%18 for k in idx})
    x=[]
    for k in idx:
        x.append([int(seq[k]==t) for t in LABELS]+[int(k//36==t) for t in range(3,6)]
              +[int(k%18==t) for t in order]+[int(seq[k-2:k]==t) for t in p])
    n=len(x[0])
    matrix,piv=solve([v+[int(k==position)] for k,v in zip(idx,x)],n)
    need(not any(r[-1] for r in matrix[len(piv):]),'detectable spike')
    fit=[F(0)]*n
    for j,k in enumerate(piv):fit[k]=matrix[j][-1]
    def estimable(a,pv):
        kernel=[]
        for j in sorted(set(range(n))-set(pv)):
            v=[F(0)]*n;v[j]=1
            for u,k in enumerate(pv):v[k]=-a[u][j]
            kernel.append(v)
        return [list(pair) for pair in PAIRS if all(z[pair[0]]==z[pair[1]] for z in kernel)]
    need(len(estimable(matrix,piv))==15,'full rank of contrasts')
    left=estimable(*solve([v for k,v in zip(idx,x) if k!=position],n))
    need(len(left)==(0 if table==0 else 3),'legacy deletion')
    return dict(table='AB'[table],position=position,strict=strict,
        changes=[str(fit[i]-fit[j]) for i,j in PAIRS],still_identified=left)

def proof():
    seq=expand()
    cases=[]
    for start in (0,3):
        for direction in (0,1):
            for strict in (False,True):
                pairs=paired(seq,start,direction,strict)
                cases.append(dict(start=start,direction=direction,strict=strict,pairs=pairs,
                    loss=omissions(seq,pairs,strict),weights=certificate(seq,pairs),bounds=norms(seq,pairs)))
    return dict(format='robust-r82-216-1',arms=ARMS,template=TEMPLATE,plan=PLAN,order=seq,reference=REFERENCE,
        comparisons=[list(p) for p in PAIRS],coverage=[coverage(seq,i,j) for i,j in ((1,6),(2,6),(2,216))],
        cases=cases,legacy=[legacy(t,k,b) for t,k in [(0,197),(1,130),(1,171)] for b in (False,True)],
        measured=None,throughput=None,decision=None)

def main():
    expected=ROOT/'robust216.json'
    q=proof()
    need(encode(q)+b'\n'==expected.read_bytes(),'design or arithmetic mismatch')
    for strict in (False,True):
        parts=[v['loss'] for v in q['cases'] if v['strict']==strict]
        print('Within row' if strict else 'Continuous',
              'verified masks',sum(t[1] for a in parts for t in a[:-1]),
              'loss boundary',sum(a[-1][2] for a in parts),'of',sum(a[-1][1] for a in parts))
    print('OK 6 legacy diagnostics. Scheduling evidence only.')
if __name__=='__main__':main()
