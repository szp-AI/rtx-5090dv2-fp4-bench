"""History diagnostics fixed from the schedule only. Do not substitute a
weighted contrast for a measured rate, number of jobs, or elapsed time.
"""
from pathlib import Path
from fractions import Fraction as F
from itertools import combinations,product
from math import lcm
from collections import Counter
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import rot_order as design
from stream_protocol import need,encode,read,sha
FILE=HERE/'rot_weights.json'
def solve(A):
    # Exact elimination on a small Gram matrix. Singular choices of support
    # are skipped. Every accepted answer is checked on the entire cell.
    m=len(A)
    q=[[F(sum(i*j for i,j in zip(x,y,strict=True)))for y in A]+[F(k<2)]for k,x in enumerate(A)]
    for i in range(m):
        k=next((j for j in range(i,m)if q[j][i]),None)
        if k is None:return None
        q[i],q[k]=q[k],q[i]
        q[i]=[v/q[i][i]for v in q[i]]
        for j in range(m):
            if j!=i:q[j]=[x-q[j][i]*y for x,y in zip(q[j],q[i],strict=True)]
    return [r[-1]for r in q]
def parts(k,block):
    need(len(block)==84,'cell')
    probes=[i for i,v in enumerate(block)if v[0]=='probe']
    hist={i:tuple(int(r[3]=='pick')for r in block[i-k:i])for i in probes if i>=k}
    common=set.intersection(*[{v for i,v in hist.items()if (block[i][3]=='pick')==b}for b in (False,True)])
    return probes,sorted(common),{i:v for i,v in hist.items()if v in common}
def weights(k,block):
    probes,keys,history=parts(k,block)
    def column(i):
        tag=block[i][3];c=int(tag=='pick');sgn=2*c-1;t=i//4
        y=[c,1-c,*[sgn*int(history[i]==v)for v in keys[1:]],sgn*t,sgn*t*t]
        if k==11:y.append(int(tag=='q0')-int(tag=='q0_repeat'))
        return y
    mat={i:column(i)for i in history}
    for n in range(len(history),len(next(iter(mat.values())))-1,-1):
        for active in combinations(history,n):
            A=list(zip(*(mat[i]for i in active)))
            dual=solve(A)
            if dual is None:continue
            den=lcm(*(x.denominator for x in dual))
            y=[int(x*den)for x in dual]
            if any(int(a*den)!=b or a*den!=b for a,b in zip(dual,y)):raise ValueError('scaling')
            scores={i:sum(a*b for a,b in zip(col,y,strict=True))for i,col in mat.items()}
            if any(v<0 if i in active else v>0 for i,v in scores.items()):continue
            w=[max(0,scores.get(i,0))for i in probes]
            for j in range(len(y)):
                need(sum(max(0,scores[i])*mat[i][j]for i in history)==den*int(j<2),'constraints')
            return dict(den=den,lambda_n=y,weights=w,positive=sum(v>0 for v in w),available=len(history))
    raise ValueError('no certificate')
def cell_schedule():
    return list(design.samples('six','pick'))[6:]
def breakdown(seq,columns):
    z={side:[]for side in range(2)}
    for i,row in enumerate(columns):
        q=seq[84*i:84*(i+1)]
        w=row['weights']
        probes=[pos+84*i for pos,t in enumerate(q)if t[0]=='probe']
        z[i%2].append([(p,F(v,row['den']),seq[p][3]=='pick')for p,v in zip(probes,w,strict=True)])
    return z
def project(seq,cells,costs):
    need(len(costs)==len(seq)==1008,'cost alignment')
    out=[]
    for subset in cells.values():
        group=[]
        for b in [0,1]:
            amount=sum(w*costs[p] for cell in subset for p,w,treated in cell if treated==b)
            group.append(amount/len(subset))
        a,b=group
        need(a>0 and b>0,'positive averages')
        out.append(dict(control_ns_floor=int(a),candidate_ns_floor=int(b),faster=b<a,
                   gain_ppm_floor=(a-b)*10**6//b,relative=a*100000>b*102244))
    return out
def evaluate(rows,mode,pick):
    saved=read(FILE)
    q=cell_schedule()
    need(len(rows)==1008+design.base(mode) and pick in design.possible(mode),'holdout')
    tail=rows[design.base(mode):]
    need(all((v['tag'] if v['tag']!=pick else 'pick')==t[3] and v['phase']==t[0]and
        v['index']==t[1] and v['side']==t[2] and v['count']==t[4]for v,t in zip(tail,q,strict=True)),'holdout rows')
    out={}
    for k in ('11','15'):
        view=breakdown(q,saved['plans'][k])
        out[k]={a:project(q,view,[v[a]for v in tail])for a in ('wall_ns','event_ns')}
    return out
def build():
    s=cell_schedule()
    plans={str(k):[weights(k,s[84*i:84*(i+1)])for i in range(12)]for k in (11,15)}
    cases={}
    raw=[dict(den=12,weights=[2 if r[3]=='pick'else 1 for r in s[84*i:84*(i+1)]if r[0]=='probe'])for i in range(12)]
    tables={'raw':raw,**plans}
    for lag in (7,8,12,16):
        times=[124000000+7000000*int(i>=lag and s[i-lag][3]=='pick')for i in range(len(s))]
        case=cases[str(lag)]={}
        for key,rows in tables.items():
            case[key]=project(s,breakdown(s,rows),times)
            if key!='raw' and lag<=int(key):
                need(all(not d['gain_ppm_floor']for d in case[key]),'unexpected contrast')
    need(all(v['relative'] for v in cases['8']['raw']),'lag-eight witness')
    for k in [11,15]:
        table=breakdown(s,plans[str(k)])
        for gap in [0,3000000]:
            costs=[]
            for i,t in enumerate(s):
                j=i//84;u=i%84
                past=s[i-k:i]if u>=k else []
                nuisance=int(sha(encode([j,[int(z[3]=='pick')for z in past]]))[:5],16)
                costs.append(124000000+nuisance+(j+1)*(31*u+5*u*u)-gap*(t[3]=='pick'))
            z=project(s,table,costs)
            need(all(v['control_ns_floor']-v['candidate_ns_floor']==gap for v in z),'known treatment')
    block=s[:84]
    _,keys,support=parts(16,block)
    need(len(keys)==1 and len(support)==2 and len({block[j][3]=='pick' for j in support})==2,'limit')
    return dict(schema='holdout-diagnostic-1',plans=plans,synthetic=cases,limit16=list(support),qualified=None)
if __name__=='__main__':
    q=build()
    if sys.argv[1:]==['--freeze']:
        with FILE.open('xb')as dst:dst.write(encode(q))
    need(encode(q)==FILE.read_bytes(),'exact weights')
    for k,v in q['plans'].items():
        print('Lag',k,sum(t['positive']for t in v),min(t['positive']for t in v))
    print('Lag eight synthetic ppm',[[v['gain_ppm_floor']for v in q['synthetic']['8'][key]] for key in ('raw','11','15')])
    print('Lag sixteen support',q['limit16'])
