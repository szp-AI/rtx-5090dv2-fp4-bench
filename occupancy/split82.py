"""Exact, offline, prospective R82 input split. No launch or score gate."""
from pathlib import Path
from itertools import combinations
from hashlib import sha256
import json
import math
import subprocess
import sys
from sympy import Matrix, zeros

HERE=Path(__file__).resolve().parent
PAIRS=list(combinations(range(6),2))
OLD=['q0',0,2,10,21,23]
NEW=['q0',0,21,10,2,23]
TARGETS=[(0,2),(21,23),(0,10)]


def need(ok,msg):
    if not ok:
        raise ValueError(msg)


def freeze(folder):
    for name,h in [('balance82.py','1234cbd817ca993436ff2e46d2bac7e8906eee2f373319d1408b32dfa8e81291'),
                   ('balance82.cjs','7bd93a2f9957a2aa20f1da44f967e512541f7dd0d7277d5dceab8ce9e1132c47')]:
        need(sha256((HERE/name).read_bytes()).hexdigest()==h,'changed '+name)
    raw=subprocess.check_output([sys.executable,'-I','-B','-S',HERE/'balance82.py',folder],timeout=180)
    report=json.loads(raw)
    s=report['balance']['sequence']
    need(len(s)==216 and report['device_pass'] is None,'base')
    return s


def design(s,group,direction,within,interaction=False):
    records=[]
    indices=[]
    for i in group:
        start=i*36+18*direction
        for j in range(2,18):
            if within and j%6<2:
                continue
            k=start+j
            pair=s[k-2:k]
            records.append((i,j,(i,pair) if interaction else pair,int(s[k])))
            indices.append(k)
    # Dummy variables ordered by level within each factor.
    cols=[[int(x==level) for x in col] for col in zip(*records) for level in sorted(set(col))]
    return Matrix(cols).T,indices


def integer(v):
    # String integers allow exact checks also outside Python.
    den=math.lcm(*(int(x.q) for x in v))
    return [str(den),[str(int(x*den)) for x in v]]


def solve(a):
    # For an estimable contrast, solve A' w=c in the column space of A.
    # This gives minimum Euclidean norm. Otherwise exhibit A v=0, c' v != 0.
    pivot=a.rref()[1]
    b=a[:,list(pivot)]
    gram=b.T*b
    rhs=zeros(a.cols,len(PAIRS))
    for i,(l,r) in enumerate(PAIRS):
        rhs[l-6,i]=1
        rhs[r-6,i]=-1
    lam=gram.inv(method='DM')*rhs[list(pivot),:]
    w=b*lam
    delta=a.T*w-rhs
    null=a.nullspace()
    cert=[]
    for i,(l,r) in enumerate(PAIRS):
        if delta[:,i].is_zero_matrix:
            coeff=zeros(a.cols,1)
            for k,j in enumerate(pivot):
                coeff[j]=lam[k,i]
            cert.append([integer(w[:,i]),integer(coeff)])
        else:
            v=next(v for v in null if v[l-6]!=v[r-6])
            cert.append([None,integer(v)])
    return cert


def available(certs):
    return {p for p,(w,_) in zip(PAIRS,certs,strict=True) if w is not None}


def contrast(arms,pair):
    i,j=map(arms.index,pair)
    return (min(i,j),max(i,j))


def audit(s):
    proofs=[]
    cells={}
    groups=list(combinations(range(6),3))
    for g in groups:
        for d in (0,1):
            for within in (False,True):
                a,idx=design(s,g,d,within)
                cert=solve(a)
                cells[g,d,within]=available(cert)
                proofs.append([g,d,within,False,idx,cert])
    # Sensitivity to allowing a separate history effect on each input.
    for g in (groups[0],groups[-1]):
        for d in (0,1):
            a,idx=design(s,g,d,False,True)
            cert=solve(a)
            need(not available(cert),'interaction changed')
            proofs.append([g,d,False,True,idx,cert])
    viable=[]
    splits=[]
    for g,h in zip(groups[:10],groups[::-1]):
        common=[]
        for within in (False,True):
            pairs=set.intersection(*(cells[t,d,within] for t in (g,h) for d in (0,1)))
            common.append(pairs)
        splits.append([g,*[len(x) for x in common]])
        for l,r in PAIRS:
            arms=OLD.copy()
            arms[l],arms[r]=arms[r],arms[l]
            if all(contrast(arms,p) in common[0]&common[1] for p in TARGETS):
                viable.append([g,arms])
        need(not all(contrast(OLD,p) in common[0]&common[1] for p in TARGETS[:2]),'unchanged split')
    need(viable==[[groups[0],NEW]],'single exchange')
    weights=[]
    for g,d,within,inter,idx,cert in proofs:
        if inter or g not in (groups[0],groups[-1]):
            continue
        need(available(cert)==set(combinations([0,2,5],2))|set(combinations([1,3,4],2)),'classes')
        for p in TARGETS:
            i,j=map(NEW.index,p)
            need(i<j,'contrast orientation')
            den,num=cert[PAIRS.index((i,j))][0]
            weights.append(dict(group=g,direction=d,within_row=within,contrast=p,
                             launch_index=idx,numerators=list(map(int,num)),denominator=int(den)))
    return proofs,splits,weights


def main(folder):
    s=freeze(folder)
    proofs,splits,weights=audit(s)
    packet=json.dumps([s,proofs],separators=(',',':')).encode()
    check=subprocess.check_output(['node',HERE/'split82.cjs'],input=packet,timeout=90)
    need(json.loads(check)==[84,1260,NEW],'integer verification')
    print(json.dumps(dict(device_run=False,order=[NEW[int(x)] for x in s],
                          split_counts=splits,weights=weights),separators=(',',':')))


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
