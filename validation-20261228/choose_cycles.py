"""How well did a lower cycle count choose a faster sparse FP4 program?"""
from pathlib import Path
from itertools import combinations
import sys, json, gzip
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import cycle_budget as cy
from position_transfer import matches
from stream_protocol import need,sha,encode,read
FILE=ROOT/'choose_cycles.json'
MODES='IMPSW'
SETS=tuple(range(3,9))
TRIALS=4
# In this order: sum SM active, elapsed, event and wall ns with counters,
# event and wall ns without, and the P counter only when it was collected.
FIELDS=['A','E','event_ns','wall_ns','plain_event_ns','plain_wall_ns','P']
METHODS={'minA':(0,1),'maxA':(0,-1),'minE':(1,1),'minEvent':(2,1),'minP':(6,1)}
def extract(path):
    raw=path.read_bytes()
    need(sha(raw)==cy.HASH,'frozen R65 capture')
    data=json.loads(gzip.decompress(raw))
    grid=matches(data)
    matrix={}
    for mode in MODES:
        matrix[mode]=[]
        for k in SETS:
            result=[]
            for tag in cy.ARMS:
                selected=[(s,r)for (arm,i,s),r in grid.items() if (i,arm)==(k,tag)]
                need(len(selected)==TRIALS and {s//4 for s,r in selected}==
                     {s%4 for s,r in selected}==set(range(TRIALS)),'slot coverage')
                v=[row for _,row in selected]
                need(all(r[mode]['T']==cy.T for r in v),'same Tensor count')
                prof=[sum(t[mode][f] for t in v) for f in ('A','E','event','wall')]
                plain=[sum(t['plain'][f] for t in v) for f in ('event','wall')]
                pole=None
                if mode=='P':
                    need(all(t[mode]['X'].denominator==1 for t in v),'integral pipeline counter')
                    pole=sum(int(t[mode]['X']) for t in v)
                result.append(prof+plain+[pole])
            matrix[mode].append(result)
    return matrix

def check(matrix):
    need(''.join(sorted(matrix))==MODES,'modes')
    for m in MODES:
        need(len(matrix[m])==len(SETS),'sets')
        for k,arms in enumerate(matrix[m]):
            need(len(arms)==4 and all(len(x)==7 for x in arms),'programs')
            for a,row in enumerate(arms):
                need(all(type(x)is int and 0<x<2**53 for x in row[:6]),'positive integers')
                active,elapsed,t,w,pt,pw,pc=row
                need(active<=elapsed and t<=w and pt<=pw,'ordering')
                need(row[4:6]==matrix['I'][k][a][4:6],'common plain replay')
                need((m=='P' and type(pc)is int and 0<pc<2**53)or(m!='P' and pc is None),'P scope')
            for vals in list(zip(*arms))[:7 if m=='P' else 6]:
                need(len(set(vals))==4,'no ranking tie')
    return matrix

def cases(matrix,metric):
    for m in MODES:
        sets=matrix[m]
        if metric=='minP' and m!='P':continue
        for i,rows in enumerate(sets):
            yield m,i,rows
def rank(matrix,name):
    index,direction=METHODS[name]
    thresholds=(0,5,10,20)
    rules={str(v):[0]*5 for v in thresholds}
    places=[[0]*4 for _ in range(4)]
    totals=[[0,0]for _ in range(4)]
    reverse=[0]*6
    by_set=[0]*6
    by_mode={}
    choice=[]
    n=0
    for mode,i,rows in cases(matrix,name):
        order=sorted(range(4),key=lambda j:direction*rows[j][index])
        choice.append(order[0]);n+=1
        for z,j in enumerate(range(2,6)):
            t=[r[j]for r in rows]
            first=t[order[0]]
            places[z][sorted(t).index(first)]+=1
            totals[z][0]+=first;totals[z][1]+=min(t)
        for u,v in combinations(order,2):
            x,y=rows[u],rows[v]
            for b in thresholds:
                r=rules[str(b)]
                r[0]+=int(1000*x[2]>(1000+b)*y[2])
                r[1]+=int(1000*y[2]>(1000+b)*x[2])
                r[2]+=int(1000*x[3]>(1000+b)*y[3] and 1000*x[2]>(1000+b)*y[2])
                r[3]+=int(1000*x[4]>(1000+b)*y[4])
                r[4]+=int(1000*y[4]>(1000+b)*x[4])
            by_mode.setdefault(mode,0)
            if x[2]>y[2]:
                by_mode[mode]+=1;by_set[i]+=1
                dx=(x[1]<y[1],x[1]*y[2]<y[1]*x[2],x[0]*y[1]>=y[0]*x[1],
                    x[3]>y[3],x[4]>y[4],x[5]>y[5])
                for j,val in enumerate(dx):reverse[j]+=int(val)
    need(sum(by_mode.values())==sum(by_set)==rules['0'][0] and
         sum(rules['0'][:2])==sum(rules['0'][3:])==6*n,'pair count')
    return dict(groups=n,places=places,totals=totals,choice=choice,reverse=reverse,
                thresholds=rules,by_input=by_set,by_mode=by_mode)

def holdout(matrix,name):
    # Choose with the other five inputs in the same counter mode.
    field,sign=METHODS[name]
    hist=[[0]*4 for _ in range(2)]
    totals=[[0,0]for _ in range(2)]
    picks=[]
    for mode,i,rows in cases(matrix,name):
        costs=[sum(sign*block[j][field] for k,block in enumerate(matrix[mode])if k!=i)
               for j in range(4)]
        need(len(set(costs))==4,'training tie')
        chosen=costs.index(min(costs))
        picks.append(chosen)
        for u,k in enumerate((4,5)):
            outcome=[x[k]for x in rows]
            val=outcome[chosen]
            hist[u][sorted(outcome).index(val)]+=1
            totals[u][0]+=val;totals[u][1]+=min(outcome)
    return dict(choices=picks,places=hist,totals=totals)

def all_stats(matrix):
    check(matrix)
    normal=[[sum(block[j][k]for block in matrix['I'])for k in (4,5)]for j in range(4)]
    return dict(plain=normal,rank={m:rank(matrix,m)for m in METHODS},
                holdout={m:holdout(matrix,m)for m in METHODS})
def document(matrix):
    return dict(version=1,capture=cy.HASH,arms=list(cy.ARMS),fields=FIELDS,inputs=list(SETS),
                tensor_per_arm=cy.T*TRIALS,matrix=matrix,study=all_stats(matrix),qualification=None)
def verify(doc):
    need(encode(doc)==encode(document(doc['matrix'])),'all summaries')
    return doc
if __name__=='__main__':
    table=verify(read(FILE))
    if len(sys.argv)>1:
        need(encode(table)==encode(document(extract(Path(sys.argv[1])))),'raw sums')
    print('30 comparisons, 180 pairs. Direct ranks and held-out results reproduced.')
