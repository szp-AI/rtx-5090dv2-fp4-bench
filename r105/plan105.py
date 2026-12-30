"""No performance score. Reference digests for independent and continued calls."""
from pathlib import Path
import sys,json
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
import trail105 as m
from trail105 import ROOT,HERE,BASE,NEW,MODULES,CHAINS,lab,design,previous,scales,enc,digest,need,WORDS
MIXED='7e23f4e8ac9a853e1c45d237dc9fbd8a859a440be94a45d4739c18f0abdd9f93'
def code():
    return {k:digest((HERE/k).read_bytes()) for k in ('trail105.py','plan105.py','verify105.py','proof105.py')}
def programs(images):
    known=scales.p.arms()
    out={t:known[t] for t in BASE}
    for key in ('image','nt','reg'):
        need(out['q0'][key]==images['images']['q0'][key],'q0 control')
    for k in NEW:
        v=images['images'][k]
        out[k]=dict(nt=v['nt'],reg=v['reg'],grid=510,warps=2040,width=16,image=v['image'])
    need(len({v['image'] for v in out.values()})==4,'programs')
    for v in out.values():
        need(v['width']*v['warps']==32640 and v['grid']*v['nt']==32*v['warps'],'shape')
    return out
def capacity(q,obs):
    need(type(obs) is dict and set(obs)==set(MODULES),'modules')
    for k,v in q['arms'].items():
        n=obs[k]
        need(type(n) is int and 0<n*v['nt']<=1536 and n*v['nt']*v['reg']<=65536,'geometry')
        need(n*170>=v['grid'] and (k not in BASE or n*170==v['grid']),'residency')
    return {k:v['nt']*obs[k]//32 for k,v in q['arms'].items()}
def schema():
    design_row,images,labels=previous.controls()
    arms=programs(images)
    alpha=[x['hashes'] for x in scales.payload()['cases']]
    coords=lab.ROUTE['samples']
    args=design_row['arguments']
    rows=[]
    for i,x in enumerate(alpha):
        for n in (1,32768):
            for j,k in enumerate(MODULES):
                rows.append(['layout' if n==1 else 'scale',i,j,k,k,n,'clear',x[2+(n>1)]])
    for i,v in enumerate(coords):
        hashes=v['hashes']
        for n in (1,32768):
            for j,k in enumerate(BASE):
                rows.append(['control',i+16,j,k,k,n,'clear',hashes[2+(n>1)]])
        z,h,matrix=labels['coordinates'][i]
        need([z,h]==[v['segment'],v['index']],'pairing')
        for k in NEW:
            for n in labels['sizes'][k]:
                group=matrix[labels['lengths'].index(n)]
                if n in (1,32768):need(group[0]==hashes[2+(n>1)],'control')
                for j,t in enumerate(['clear','plus','minus']):
                    rows.append(['signed',i+16,j,k,k,n,t,group[j]])
    mixed=json.loads(design.fixed(HERE/'mixed105.json',MIXED))['rows']
    index=0
    for j,t in enumerate(CHAINS):
        for k,i,n,r in m.steps(j,t):
            x=mixed[index]
            need(x[:5]==[t,k,i,n,r] and x[5]==sum(v[0]*2 for v in args[t][:k+1]),'partial sum')
            rows.append(['mixed',i+16,k,design.function(t),t,n,'keep' if r else 'clear',x[-1]])
            index+=1
    need(index==len(mixed)==199,'prefixes')
    for i,x in enumerate(alpha):
        for j,t in enumerate(CHAINS):
            rows.append(['chain',i,j,design.function(t),t,32768,'full',x[3]])
    need(Counter(r[0] for r in rows)==dict(layout=64,scale=64,control=112,signed=1008,mixed=199,chain=96),'coverage')
    need(len(rows)==len(set(map(tuple,rows)))==1543,'duplicates')
    return dict(r104=m.R104,r97=m.R97,design=previous.PLAN,labels=previous.LABELS,mixed=MIXED,
        arms=arms,cases=rows,arguments={k:args[k] for k in CHAINS},
        inputs=[v[:2] for v in alpha]+[v['hashes'][:2] for v in coords],initial_c=labels['input_digests'],
        words=WORDS,speed_credit=0)
def sequence(q,row):
    phase,i,j,k,t,n,state,gold=row
    if state=='full':return q['arguments'][t]
    if k in BASE:return [[n]]
    return [[n,int(state!='clear')]]
def manifest(q):
    order=q['cases']
    branches=Counter(x[0] for x in order)
    launches=sum(len(sequence(q,v)) for v in order)
    need(launches==4631 and len(order)==1543,'total')
    return dict(plan=digest(enc(q)),counts=dict(branches),launches=launches,results=len(order),
      output_words=len(order)*WORDS,throughput=None)
if __name__=='__main__':
    q=schema()
    print(manifest(q));print([(k,v['reg'],v['grid'],v['nt']) for k,v in q['arms'].items()])