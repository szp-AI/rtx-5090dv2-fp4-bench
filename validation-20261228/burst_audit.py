"""Count continuous errors at every start. Work with gaps between visible groups.
No CUDA code and no credited operations.
"""
from pathlib import Path
from collections import Counter
import sys,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import burst_phase as b
from burst_phase import require,digest,dump
REV='7b0eac96a4db594a17c4df1b8a803dd702d32127'
PIN='b2f714cfcd20c3acb5e82f1e0183fdda321e2ed6726f5ad1641b79e288571126'
R119={1:(0,25,20,3,28,23,15,10,5,18,13,8),3:(0,8,3,14,29,7,16,25,20,28,13,22),
      6:(0,3,6,9,12,15,13,16,19,22,25,28)}
LEVEL={1:11815,3:13503,6:13950}
def gaps(u,n):
    z=sorted(u)
    return [v-k for k,v in zip(z,z[1:]+[z[0]+n])]
def curve(m,jobs):
    q=30//m
    visible=set(7*v%q for v in jobs)
    d=gaps(visible,q)
    return [m*sum(min(length,g)for g in d) for length in range(1,31)]
def score(y):
    return sum((30-j)*n for j,n in enumerate(y))
def intervals(m,t):
    out=[]
    for q in [30//m,30]:
        for step in (1,6,12):
            hits=[[]for _ in range(step*q)]
            for i,v in enumerate(t):hits[(i%step)*q+v%q].append(i//step)
            absent=sum(not g for g in hits)
            first=max((g[0]*step+k//q+1 for k,g in enumerate(hits) if g),default=None)
            longest=max((max(gaps(g,len(t)//step))for g in hits if g),default=None)
            out.append([absent*(30//q)*30,None if absent else first,None if absent else longest])
    return out
def sequence(model,key):
    m=b.FOLDS[key]
    if model=='initial':return [i%30 for i in range(360)]
    if model=='block30':return [b.prior.base(m,i,'block30')for i in range(900)]
    if model=='R119':return [(i//12+R119[m][i%12])%30 for i in range(360)]
    phase=b.prior if model=='prior' else b
    return [phase.stamp(key,i)[2] for i in range(360)]
def one(model,key):
    m=b.FOLDS[key]
    baseline=curve(m,range(6))
    require(score(baseline)==LEVEL[m],'R112')
    t=sequence(model,key)
    rows=[curve(m,(t+t[:5])[i:i+6])for i in range(len(t))]
    counts=[score(y)for y in rows]
    low=[min(a) for a in zip(*rows)]
    high=[max(a) for a in zip(*rows)]
    risk=[sum(a<ref for a in vec)for vec,ref in zip(zip(*rows),baseline)]
    if model=='corrected':
        require(sum(risk)==0 and min(counts)>=LEVEL[m],'per-duration regression')
        require(all(b.stamp(key,i)==(i,i%6,r,150 if i%12<6 else 105)for i,r in enumerate(t)),'placement')
    window=intervals(m,t)
    return dict(model=model,key=key,m=m,period=len(t),low=min(counts),high=max(counts),
        below=sum(v<LEVEL[m]for v in counts),first_low=counts.index(min(counts)),
        total=sum(counts),hist=sorted([k,v]for k,v in Counter(counts).items()),
        min_at_length=low,max_at_length=high,loss_at_length=risk,spacing=window,
        rotation=digest(bytes(t)),coverage=digest(dump(rows)),copies=60+30*m,byte_count=983040+b.BODY*m)
def check():
    data=[]
    for key in b.FOLDS:
        if key!='tight31':
            data.extend(one(k,key)for k in ['initial','block30','R119'])
        previous=one('prior',key);new=one('corrected',key)
        require([g[2] for g in previous['spacing']]==[g[2]for g in new['spacing']],'watch gaps')
        require(all(t[0]==0 and t[1]<=360 for t in new['spacing']),'joint coverage')
        data.extend([previous,new])
    require([[r['low'],r['high'],r['below']]for r in data if r['model']=='R119']==
            [[9410,11533,360],[13332,13503,90],[13950,13950,0]],'earlier schedules')
    require([r['low']for r in data if r['model']=='corrected']==[12027,12054,13503,13950],'new minima')
    return dict(schema='continuous-errors-1',work=0,device=False,original_revision=REV,rotation_source=PIN,
         source=digest((HERE/'burst_phase.py').read_bytes()),prior=digest((b.ROOT/'tap_phase.py').read_bytes()),
         offsets=b.OFFSETS,order=b.ORDER,lookup=b.TABLE,rows=data)
if __name__=='__main__':
    d=check()
    for r in d['rows']:
        print(r['key'],r['model'],r['low'],r['high'],r['below'],sum(r['loss_at_length']))
    z=HERE/'burst_summary.json'
    if sys.argv[1:]==['--write']:
        with z.open('xb')as f:f.write(dump(d)+b'\n')
    require(z.read_bytes()==dump(d)+b'\n','published results')
