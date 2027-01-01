"""Small certificate for the twenty-four optimal three-copy projections.
Run the independent search programs to regenerate all admissible words.
"""
from pathlib import Path
import sys,itertools,json,collections
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import tri_phase as p
from tri_phase import dump,require,digest
from burst_audit import intervals
def code(k,i):
    u=i+k
    return (u//12+p.SOURCE[u%12]-p.SOURCE[k])%30
def projection(k,sign):
    return tuple((sign*7*code(k,i))%10 for i in range(120))
def gap(v):
    return max(b-a for a,b in zip(v,v[1:]+[v[0]+360]))
def high_bound(v):
    # For one residue and an exact copy position, start with one of the
    # three matching even-fill visits to each slot. Gap <=33 forces the
    # corresponding odd-fill visit. Quotient common shifts by 120 jobs.
    allowed=[];earliest=0
    for k in range(6):
        i,=[x for x in range(k,120,12) if v[x]]
        j,=[x for x in range(k+6,120,12) if v[x]]
        lag=(j-i)%120
        require(lag in (42,54,66,78),'projected slot displacement')
        matches=[]
        for b in range(3):
            start=i+120*b
            stop=(start+120+lag)%360
            require(v[start%120] and v[stop%120] and stop%12==k+6,'lift')
            matches.append((start,stop))
            earliest=max(earliest,min(start,stop)+1)
        allowed.append(matches if k else matches[:1])
    counts=collections.Counter(gap(sorted(i for pair in hits for i in pair))
                               for hits in itertools.product(*allowed))
    require(sum(counts.values())==243 and min(counts)==41 and counts[41]==1,'exact-position lower bound')
    return earliest
def verify(q):
    require(len(q)==120 and q[0]==0,'projection')
    require(all(set(q[h::12])==set(range(10))for h in range(12)),'fixed marker')
    for i in range(120):
        require(len({q[(i+j)%120] for j in range(13)})==10,'global gap')
        require(len({q[(i+j*6)%120]for j in range(13)})==10,'slot gap')
    hits=[]
    for s in (1,6,12):
        perfect=0
        for i in range(120):
            positions={q[(i+j*s)%120]for j in range(6)}
            y=sorted(positions)
            d=[end-start for start,end in zip(y,y[1:]+[y[0]+10])]
            require(len(y)==6 and sum(min(x,2)for x in d)>=9 and max(d)<=3,'all durations')
            perfect+=int(max(d)==2)
        hits.append(perfect)
    require(hits==[10,80,0],'perfect two-end windows')
    return max(high_bound([r==k for r in q])for k in range(10))
def prefix(q,mod):
    seen=set();ans=[]
    for i,r in enumerate(q):
        seen.add((i%6,r%mod))
        ans.append(len(seen))
    return ans
def stats(k):
    rows=[code(k,i)for i in range(360)]
    layout=intervals(3,rows)
    require([g[2]for g in layout]==[13,13,10,41,33,30],'spacing')
    short=prefix(rows,10);exact=prefix(rows,30)
    require(short.index(60)+1==layout[1][1] and exact.index(180)+1==layout[4][1],'front')
    return dict(advance=k,offsets=rows[:12],first=layout[1][1],fixed_copy=layout[4][1],
        seen_64=short[63],lower_bound=verify(projection(k,1)),
        rotation=digest(bytes(rows)))
def check():
    words=sorted(''.join(map(str,projection(i,k)))for i in range(12)for k in (-1,1))
    require(len(set(words))==24,'distinct projections')
    scores=[stats(i)for i in range(12)]
    require(all(q['lower_bound']==q['fixed_copy']for q in scores),'bound attained')
    require(min(q['first']for q in scores)==72 and max(q['seen_64']for q in scores)==56,'tradeoff')
    base=[code(0,i)for i in range(360)]
    plans=[]
    for k,n in p.ADVANCE.items():
        u=[p.stamp(k,i) for i in range(360)]
        t=[v[2]for v in u]
        require(t==[code(n,i) for i in range(360)]and
             all((i,s,w)==(i,i%6,105 if i%12>=6 else 150)for i,s,r,w in u),'placement')
        def dips(mod):
            return [i+1 for i,(x,y) in enumerate(zip(prefix(t,mod),prefix(base,mod)))if x<y]
        plans.append(dict(name=k,advance=n,weaker=dips(10),weaker_copy=dips(30)))
    probe=json.loads((HERE/'tri_host.json').read_bytes())
    require(probe['device'] is False and probe['credited_operations']==0 and
          probe['phase']==digest((HERE/'tri_phase.py').read_bytes()) and
          probe['code']==digest((HERE/'tri_replay.py').read_bytes()) and
          probe['negative_states']==68 and len(probe['policies'])==2,'host only')
    for r in probe['policies']:
        require(r['joint']==r['jobs']==360 and r['slot_rotations']==180 and
            r['omitted_words_rejected']==24 and r['checked_bytes']==360*(60*16384+3*16711680)
            and r['checked_words']==360*3*4177920 and r['copies']==54000,'CPU comparisons')
    return dict(schema='three-rotation-1',sources=['tri_search.c','tri_search.cjs'],steps=[1,6,12],
        groups=[13,13,10],exact=[41,33,30],slots=6,columns=1956,compatible=816,
        projections=words,offset_choices=scores,selected=plans,device=False,credited_ops=0)
if __name__=='__main__':
    result=check()
    path=HERE/'tri_choices.json'
    if sys.argv[1:]==['--write']:
        with path.open('xb')as f:f.write(dump(result)+b'\n')
    else:
        for name in sys.argv[1:]:
            require(Path(name).read_text('ascii').splitlines()==result['projections'],'projection list')
    require(path.read_bytes()==dump(result)+b'\n','saved calculations')
    print('Three copies, shifts and exceptions',result['selected'])
