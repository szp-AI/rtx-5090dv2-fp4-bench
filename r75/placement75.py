"""Descriptive post-run association and sensitivity to the time boundary."""
from pathlib import Path
from collections import Counter
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scheme75 import HOME,THRESHOLD,encoded,need,digest
import audit75,archive75
def fold(v):
    t=sorted(v);n=len(t)
    return [] if not n else [n,t[0],t[(n-1)//2]+t[n//2],t[-1],sum(t)]
def panel(rows):
    known=[r for r in rows if r['extra'] is not None]
    a=[r for r in known if not r['extra']]
    b=[r for r in known if r['extra']]
    def extent(q):
        return dict(n=len(q),wall_ns=fold(r['wall'] for r in q),event_ns=fold(r['event'] for r in q),
             tail_ns=fold(r['tail'] for r in q),residual_ns=fold(r['wall']-r['tail'] for r in q),
             over=sum(r['wall']>THRESHOLD for r in q),last_high=sum(r['last_high'] for r in q),
             last_max=sum(r['last_max'] for r in q))
    gap=min(r['wall'] for r in b)-max(r['wall'] for r in a) if a and b else None
    return dict(unknown=len(rows)-len(known),balanced=extent(a),uneven=extent(b),separation_ns=gap)
def analyse():
    buf=archive75.unpack(json.loads((HOME/'catalog75.json').read_bytes()))
    data=json.loads(gzip.decompress(buf))
    score,obs=audit75.check(buf)
    need(encoded(score)==(HOME/'analysis75.json').read_bytes().strip() and score['timing_eligible'],'source')
    tags=['d2','t2','b2','t4','b4']
    rows=[]
    for t in obs:
        if t['row']<24:continue
        s=data['rows'][t['row']];k=t['placement']
        need(s['phase']=='measure' and t['tag']==s['tag'] and s['tag'] in tags,'scope')
        rows.append(dict(tag=s['tag'],round=s['side'],input=s['index'],wall=s['wall_ns'],event=s['event_ns'],
              extra=k and k['extra'],above=k and k['above'],last_high=k and k['last_excess'],
              last_max=k and k['last_maximum'],tail=k and k['tail_ns']))
    need(len(rows)==240 and Counter(r['tag'] for r in rows)=={k:48 for k in tags},'count')
    def parts(key,values):return {str(t):panel([r for r in rows if r[key]==t]) for t in values}
    bands=[]
    for limit in range(122,134):
        g=[r for r in rows if r['extra'] is not None]
        bands.append([limit,sum(r['wall']>limit*10**6 and not r['extra'] for r in g),
                            sum(r['wall']<=limit*10**6 and r['extra']>0 for r in g)])
    return dict(source=score['source'],threshold_ns=THRESHOLD,all=panel(rows),tags=parts('tag',tags),
        inputs=parts('input',range(2,8)),rounds=parts('round',range(4)),
        extra_counts=sorted([t,num] for t,num in Counter((r['tag'],r['extra'],r['above']) for r in rows
            if r['extra'] is not None).items()),sensitivity=bands,causal=False)
if __name__=='__main__':
    p=analyse()
    if len(sys.argv)==1:print(encoded(p).decode())
    else:
        need(sys.argv[1:]==['--verify'] and encoded(p)==(HOME/'placement75.json').read_bytes().strip(),'association')
        print('R75 placement, separation ns',p['all']['separation_ns'])
