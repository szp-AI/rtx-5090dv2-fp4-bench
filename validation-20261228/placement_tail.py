"""Offline bounds on sampled block endpoints in the previously recorded R75 runs."""
import sys,json
from pathlib import Path
from collections import Counter,defaultdict
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import marker_order as mo
from stream_protocol import need,sha,encode
TAGS=('t2','b2','t4','b4')
CUT=127000000
FILE=ROOT/'placement_tail.json'
BASE='first_spread_hi last_spread_lo last_spread_hi shortest_inner widest_gap'.split()
EXTRA='level_sep excess_sep excess_lead tail_lo tail_hi wall_lo wall_hi event_lo event_hi'.split()

def window(blocks,quota):
    a,b,c,d=zip(*blocks)
    # Any choice of one permitted endpoint per block is inside this envelope.
    inside=sorted(zip(b,c))
    stop=inside[0][0];gap=0
    for start,end in inside:
        gap+=max(0,start-stop);stop=max(stop,end)
    return (len(a),min(a),min(b),max(c),max(d),
            sorted(b)[quota] if len(b)>quota else 0,min(z-y for y,z in inside),gap)

def sample(r):
    w=r['warps'];k=48//w
    need(r['phase']=='measure' and r['tag'] in TAGS and w==int(r['tag'][1]) and
         r['mode']==(2 if r['tag'][0]=='t' else 3),'group')
    roles,data=mo.records(r['markers'],w)
    blocks=defaultdict(list)
    for i,loc in enumerate(roles):
        v=data[i*w:i*w+w]
        need(all(0<=q[0]<=q[1]<q[2]<=q[3] and all(t%32==0 for t in q[:4])for q in v),'readings')
        blocks[loc].append((min(y[0]for y in v),max(y[1]for y in v),min(y[2]for y in v),max(y[3]for y in v)))
    need(set(blocks)==set(range(170)) and sum(map(len,blocks.values()))==8160//w,'sample count')
    sm=[window(blocks[j],k)for j in range(170)]
    n,a,b,c,d,_,s,g=zip(*sm)
    need(min(s)>0 and max(g)==0 and min(a)==0 and max(d)==r['markers']['span_ns'],'common interval')
    base=[max(b)-min(a),max(c)-min(d),max(d)-min(c),min(s),max(g)]
    need((max(n)>k)==(r['wall_ns']>CUT)==(r['event_ns']>CUT),'threshold')
    if max(n)==k:return base,None
    ranks=sorted(set(n))
    # Python compares adjacent observed counts, Node directly checks every pair.
    gap=min(min(u[3]for u in sm if u[0]==z)-max(u[4]for u in sm if u[0]==y)
            for y,z in zip(ranks,ranks[1:]))
    high=[v for v in sm if v[0]>k];other=[v for v in sm if v[0]<=k];ordinary=[v for v in other if v[0]==k]
    sep=min(t[3]for t in high)-max(t[4]for t in other)
    lead=max(t[3]for t in other)-max(t[5]for t in high)
    lower=max(t[3]for t in high)-max(t[4]for t in other)
    upper=max(t[4]for t in high)-max(t[3]for t in other)
    need(gap>0 and lead>0 and 0<sep<=lower<=upper,'separation')
    ext=[gap,sep,lead,lower,upper,r['wall_ns']-upper,r['wall_ns']-lower,r['event_ns']-upper,r['event_ns']-lower]
    pairs=(170**2-sum(f*f for f in Counter(n).values()))//2
    same=[len(ordinary),min(t[3]for t in ordinary),max(t[4]for t in ordinary)] if ordinary else []
    return base,[pairs,ext,same]

def bands(names,rows):
    return {name:[min(v),max(v)]for name,v in zip(names,zip(*rows),strict=True)}
def aggregate(folder):
    doc,report=mo.source.extract(Path(folder))
    need(doc['complete'] is True and len(doc['rows'])==600 and report['source']==mo.source.SOURCE,'source')
    buckets=defaultdict(list)
    for r in doc['rows'][24:]:
        if r['tag'] in TAGS:
            a,z=sample(r)
            buckets[r['tag']].append([r['index'],r['wall_ns'],r['event_ns'],a,z])
    tables={};residual=[]
    for tag in TAGS:
        x=buckets[tag]
        need(Counter(y[0]for y in x)==Counter({i:8 for i in range(2,8)}),'fixed input count')
        base=[r for r in x if r[4] is None];high=[r for r in x if r[4] is not None]
        tables[tag]=dict(balanced=len(base),uneven=len(high),pairs=sum(r[4][0]for r in high),
            base=bands(BASE,[r[3] for r in base]),mixed=bands(BASE,[r[3]for r in high]),
            bounds=bands(EXTRA,[r[4][1]for r in high]))
        for ip,wall,ev,_,(_,z,ordinary) in high:
            if z[6]>CUT or z[8]>CUT:
                need(z[5]>CUT and z[7]>CUT,'robust exception')
                same=[r[1]for r in base if r[0]==ip]
                residual.append(dict(tag=tag,count=len(same),ref=[min(same),max(same)],
                    normal=ordinary,wall=[z[5],z[6]],event=[z[7],z[8]],tail=[z[3],z[4]]))
    return dict(format='r75-endpoints-1',source=mo.source.SOURCE,bands=tables,exceptions=residual,
                sample_digest=sha(encode(dict(buckets))),new_runs=0,qualified=None)
def verify(q):
    need(q['format']=='r75-endpoints-1' and q['new_runs']==0 and q['qualified'] is None and
         q['source']==mo.source.SOURCE and set(q['bands'])==set(TAGS),'scope')
    z=list(q['bands'].values())
    need(sum(x['pairs']for x in z)==164669 and sum(x['uneven']for x in z)==30,'comparisons')
    for x in z:
        need(x['balanced']+x['uneven']==48 and set(x['bounds'])==set(EXTRA),'group')
        for group in ('base','mixed'):
            row=x[group]
            need(set(row)==set(BASE) and row['first_spread_hi'][1]<=96 and
                 row['shortest_inner'][0]>0 and row['widest_gap']==[0,0],'span')
        need(x['base']['last_spread_hi'][1]<813000 and x['mixed']['last_spread_lo'][0]>10270000,'last spread')
        need(x['bounds']['excess_sep'][0]>=5345024 and x['bounds']['level_sep'][0]>=3457632 and
             x['bounds']['excess_lead'][0]>=10848160,'lower bounds')
    need(len(q['exceptions'])==1,'one exception')
    x=q['exceptions'][0]
    need(x['tag']=='t2' and x['count']==6 and x['normal'][0]==166 and x['normal'][1]>CUT>x['ref'][1] and
         x['wall'][0]>CUT and x['event'][0]>CUT,'residual')
if __name__=='__main__':
    if len(sys.argv)>1:
        q=aggregate(sys.argv[1]);verify(q)
        if '--write' in sys.argv:
            with FILE.open('xb')as f:f.write(encode(q)+b'\n')
        need(q==json.loads(FILE.read_text()),'aggregate')
    verify(json.loads(FILE.read_text()))
    print('192 batches, 164669 count comparisons. Existing R75 data only.')
