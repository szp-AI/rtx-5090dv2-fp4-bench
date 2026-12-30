"""Matched sparse FP4 screen. A finite experiment and exact integer contrasts."""
from pathlib import Path
from collections import Counter
from functools import lru_cache
from fractions import Fraction as F
from itertools import combinations,product
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE if (HERE/'six_pilot.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(ROOT)]
from stream_protocol import need,sha,encode,read,save,WORDS,OPS
import six_match as first
from mosaic_setup import TYPES,WIDTH,TAGS,definitions,label,INFILE,verify
PLAN=HERE/'mosaic_plan.json'
SOURCES=first.SOURCES+('six_match.json mosaic6.py mosaic6.json mosaic6.cu mosaic_host.py mosaic_ref.cu '
    'basis_host.in scale_trace.py scale_trace.json mosaic_setup.py mosaic_inputs.json mosaic_plan.py '
    'mosaic_pilot.py mosaic_test.py mosaic_dual.cjs').split()
VERSION='mosaic-five-cyclic-1'
DEN=13650
AXES=first.AXES
CUT=3352000
START=374
def order(deck):
    return sorted(TYPES,key=lambda k:sha((VERSION+'/'+deck+'/'+k).encode('ascii')))
def widths(j):
    return [WIDTH[(j+p)%4] for p in (0,1,3,2)]
def rows_at(j,w):
    r=widths(j).index(w)
    return [START+j*208+u*26+5*v for u in (r,7-r) for v in range(1,6)]
def records(deck):
    base=order(deck)
    for k in TAGS:yield ('layout',0,-1,k,1)
    for j in range(20):
        for k in (TAGS if j%2 else reversed(TAGS)):yield ('scale',7+j,-1,k,1)
    for k in reversed(TAGS):yield ('warmup',1,-1,k,1)
    for j in range(5):
        lead=[label(base[(j+k+1)%5],w) for k,w in enumerate(WIDTH)]
        for rev in (0,1):
            for w in (widths(j)[::-1] if rev else widths(j)):
                seq=[label(base[(j+t)%5],w) for t in (0,1,4,2,3)]
                if rev:seq.reverse()
                yield ('bridge',j+2,rev,seq[-1],4)
                for tag in seq:
                    for r,k in enumerate(lead):yield ('lead'+str(r+1),j+2,rev,k,4)
                    yield ('probe',j+2,rev,tag,4)

def matrix(slot,b,c):
    # Fixed effects: five current labels, four contrasts for the earlier label, one time slope.
    vals=[*range(5),*reversed(range(5))]
    prev=[b,0,1,2,3,c,4,3,2,1]
    return [[int(t==k) for k in range(5)]+[int(u==k) for k in range(4)]+
            [26*(slot if i<5 else 7-slot)+5*(1+i%5)] for i,(t,u) in enumerate(zip(vals,prev))]
def weights(slot,b,c):
    x=matrix(slot,b,c)
    a=[list(map(F,r))+[F(k==i) for k in range(10)] for i,r in enumerate(x)]
    for k in range(10):
        row=next((i for i in range(k,10) if a[i][k]),None)
        if row is None:return {}
        a[row],a[k]=a[k],a[row]
        a[k]=[v/a[k][k] for v in a[k]]
        for i in range(10):
            if i!=k and a[i][k]:
                a[i]=[v-a[i][k]*u for u,v in zip(a[k],a[i])]
    return {(i,j):[u-v for u,v in zip(a[i][10:],a[j][10:])] for i,j in combinations(range(5),2)}
def arr(v):return [v.numerator,v.denominator]
def gains(g):
    return (max(sum(map(abs,w)) for w in g.values()),max(sum(x*x for x in w) for w in g.values()))
@lru_cache
def bridge_table():
    out=[]
    for k in range(4):
        stats={(a,b):gains(g) for a,b in product(range(5),repeat=2) if (g:=weights(k,a,b))}
        chosen=stats[4,0]
        need(len(stats)==21 and [x for x,v in stats.items() if v[1]==min(s[1] for s in stats.values())]==[(4,0)],
             'conditional variance minimum')
        best=min(stats,key=lambda p:stats[p][0])
        need(best==(2,2),'bounded error minimum')
        out.append(dict(invertible=len(stats),cyclic=list(map(arr,chosen)),center=list(map(arr,stats[best])),
                        self_bridge=list(map(arr,stats[0,4]))))
    return out
@lru_cache
def coefficients(k):
    out={}
    x=matrix(k,4,0)
    for (i,j),z in weights(k,4,0).items():
        vec=[int(v*DEN) for v in z]
        need(all(v*DEN==u for v,u in zip(z,vec)),'denominator')
        for col in range(10):
            need(sum(r[col]*u for r,u in zip(x,vec))==DEN*(int(i==col)-int(j==col)),'contrast')
        out[i,j]=vec
        out[j,i]=[-t for t in vec]
    return out

def geometry(seq):
    need(len(seq)==1414 and sum(r[-1] for r in seq)==4534,'batch count')
    need(Counter(q[0] for q in seq)==dict(layout=17,scale=340,warmup=17,probe=200,bridge=40,
        lead1=200,lead2=200,lead3=200,lead4=200),'phases')
    need(all(r[4]==(1 if i<START else 4) for i,r in enumerate(seq)),'batch lengths')
    need(Counter(q[3] for q in seq)=={k:(230 if k=='q0' else 74) for k in TAGS},'work per program')
    for t in range(22):
        part=seq[17*t:17*(t+1)]
        need(set(r[3] for r in part)==set(TAGS) and
             all(r[1]==(0 if t==0 else 1 if t==21 else 6+t) for r in part),'test matrix')
    ranks=Counter();prev=Counter();hist=Counter();positions=set()
    for j in range(5):
        shared=set()
        for w in WIDTH:
            ix=rows_at(j,w)
            positions.update(ix)
            names=[seq[i][3] for i in ix]
            need(names[5:]==names[4::-1] and set(names)=={label(t,w) for t in TYPES},'treatments')
            need(len(coefficients(widths(j).index(w)))==20,'contrasts')
            for r,i in enumerate(ix):
                phase,n,side,tag,count=seq[i]
                need(phase=='probe' and side==r//5 and n==j+2 and
                     seq[i-5][0]==('bridge' if r%5==0 else 'probe') and
                     seq[i-5][3]==names[5*side+(r-1)%5] and
                     all(q[1]==n and q[2]==side for q in seq[i-5:i]),'preceding probe')
                need(i+ix[9-r]==2*(START+208*j)+212,'global mirror')
                need([z[0] for z in seq[i-4:i]]==['lead1','lead2','lead3','lead4'],'prefix')
                shared.add(tuple(t[3] for t in seq[i-4:i]))
                ranks[w,tag,r]+=1
                prev[w,tag,seq[i-5][3]]+=1
        need(len(shared)==1,'fixed previous 16 launches across all widths')
        hist.update(shared.pop())
    need(positions=={i for i,q in enumerate(seq) if q[0]=='probe'} and len(ranks)==200 and
         set(ranks.values())=={1} and sorted(prev.values())==[2]*40+[3]*40 and
         hist=={t:4 if t=='q0' else 1 for t in TAGS},'balanced comparisons')
    return dict(epochs=5,rows=len(seq),launches=4534,full_launches=4517,verified_words=4534*WORDS,
        scale_words=340*WORDS,scored_batches=len(positions),scored_launches=800,
        common_preceding_launches=16,contrasts_per_axis=200,assignment=sha(encode(seq)),
        direct_threshold_ns=4*OPS//CUT)
def source(k):
    return sha(((HERE if k.startswith('mosaic_') and k not in ('mosaic_host.py','mosaic_ref.cu') else ROOT)/k).read_bytes())
def make_plan():
    deck=verify(read(INFILE))
    return dict(schema=VERSION,device_run=False,deck=deck,arms=definitions(),order=order(deck),
        exposure=geometry(list(records(deck))),bridges=bridge_table(),den=DEN,goal_milli=CUT,
        ops=OPS,words=WORDS,max_seconds=175,source={k:source(k) for k in SOURCES})
def locked():
    p=make_plan()
    need(encode(p)==PLAN.read_bytes(),'locked plan')
    return p

def axis(r,k):return r['checked_ns']-r['include_start'] if k=='checked_ns' else r[k]
def contrast(group,j,w,a,b):
    f=[r['tag'] for r in group[:5]]
    p=f.index(label(a,w));q=f.index(label(b,w))
    vec=coefficients(widths(j).index(w))[p,q]
    def diff(k):
        v=[axis(r,k) for r in group]
        raw=v[p]+v[9-p]-v[q]-v[9-q]
        return [raw,sum(z*t for z,t in zip(vec,v))]
    return [sum(map(abs,vec)),*[diff(k) for k in AXES]]
def summarize(rows,capacities):
    results={};control={}
    for w in WIDTH:
        cells=[[rows[i] for i in rows_at(j,w)] for j in range(5)]
        group=[r for cell in cells for r in cell]
        arms={};pairs={}
        for t in TYPES:
            tag=label(t,w)
            hit=[r for r in group if r['tag']==tag]
            need(len(hit)==10,'formal trials')
            timing={}
            for k in AXES:
                v=[axis(r,k) for r in hit]
                timing[k]=dict(total_ns=sum(v),min_ns=min(v),milli=40*OPS//sum(v),
                        at_goal=sum(CUT*u<=4*OPS for u in v),sides=[sum(v[d::2]) for d in (0,1)])
            arms[t]=dict(capacity=capacities[tag],timing=timing)
        for a,b in combinations(TYPES,2):
            pairs[a+'-'+b]=[contrast(cell,j,w,a,b) for j,cell in enumerate(cells)]
        results[str(w)]=dict(arms=arms,pairs=pairs)
    for k in AXES:
        base=[cell['arms']['q0']['timing'][k]['total_ns'] for cell in results.values()]
        control[k]=[min(base),max(base),max(base)-min(base)]
    scored=[r for r in rows if r['phase']=='probe']
    return dict(widths=results,control_ns=control,den=DEN,contrast_axes=list(AXES),
        all_batch_time_ns=rows[-1]['checked_ns']-rows[0]['include_start'],
        fastest_ns={k:min(axis(r,k) for r in scored) for k in AXES},
        observed_words=sum(r['words'] for r in rows),qualification=None,continuous_seconds=None)
if __name__=='__main__':
    need(sys.argv[1:] in (['--freeze'],['--verify']),'mode')
    if sys.argv[1]=='--freeze':
        need(not PLAN.exists(),'existing plan')
        save(PLAN,make_plan(),False)
    p=locked()
    print(VERSION,sha(encode(p)),p['exposure'])
