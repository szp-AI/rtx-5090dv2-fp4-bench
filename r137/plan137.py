"""Two balanced panels with fresh late assignments to control, direct and graph versions."""
from pathlib import Path
from collections import Counter
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base137 import enc,need,sha,graph,classic as p,LOCKS,key,HERE
BASE=list(graph.CONTROLS)
TAGS=BASE+list(graph.DIRECT)+list(graph.GRAPHS)
CANDIDATES=[['g1','g31','g64'],['g16','g24','g32']]
PANELS=[BASE+[t for label in group for t in (graph.tag(label),label)] for group in CANDIDATES]
FIRST=42
DRAW=FIRST+768
PROFILE=DRAW+864
END=PROFILE+192
WORDS=4177920
OPS=70093866270720
def fixed(i,n):
    lookup=dict(zip(p.PANELS[n],PANELS[n],strict=True))
    return [lookup[v] for v in p.fixed(i,n)]
def layout():
    for i in range(3):
        for j,t in enumerate(TAGS):yield ('warm' if i else 'layout',i,j,t)
def calibrated():
    for i in range(6):
        for pos,n in enumerate(p.panels(i)):
            for j,t in enumerate(fixed(i,n)):yield ('plain',i+3,64*pos+j,t)
def select(rows):
    need(len(rows)==768,'complete calibration')
    for r,want in zip(rows,calibrated(),strict=True):
        need(tuple(r[k] for k in ('phase','index','slot','tag'))==want,'calibration order')
        need(all(type(r[t]) is int and 0<r[t]<1400*10**6 for t in p.TIMES),'calibration clocks')
    def rank(tag):
        found=[r for r in rows if r['tag']==tag]
        need(Counter(v['index'] for v in found)==dict.fromkeys(range(3,9),8),'nomination counts')
        return max(sum(r[t] for r in found) for t in p.TIMES)
    return [min(group,key=rank) for group in CANDIDATES]
def pairs(names):
    need(type(names) is list and len(names)==2 and all(t in group for t,group in zip(names,CANDIDATES)),'selection')
    return [[control,t] for t in names for control in BASE+[graph.tag(t)]]
def hold(names,bits):
    need(type(bits) is list and len(bits)==864 and all(type(z) is int and z in (0,1) for z in bits),'draws')
    controls=pairs(names)
    for i in range(6):
        for j,k in p.probes(i):
            yield ('draw',i+3,j,controls[k][bits[i*144+j]])
def profiles():
    out=[]
    for i in range(6):
        for n in p.panels(i):
            first=fixed(i,n)[:8]
            out.append(dict(index=i+3,mode='EATRW',tags=first+first[::-1],panel=n))
    return out
def order(names,bits):
    yield from layout()
    yield from calibrated()
    yield from hold(names,bits)
    for g in profiles():
        for j,t in enumerate(g['tags']):yield ('profiled',g['index'],j,t)
def schema():
    q=graph.verify()
    spec=p.schema()
    need(q['series']==sha(enc(spec)) and q['primary']==123 and q['words']==WORDS and spec['ops']==OPS,'parents')
    need(len(TAGS)==len(set(TAGS))==14 and set(TAGS)==set(sum(PANELS,[])),'programs')
    for i in range(6):
        for n in (0,1):need(Counter(fixed(i,n))==dict.fromkeys(PANELS[n],8),'panel')
        need(Counter(k for j,k in p.probes(i))==dict.fromkeys(range(6),24),'pair order')
    return dict(parents=LOCKS,commands=sha(enc(q)),keys={t:key(t) for t in TAGS},arms=spec['arms'],
        outputs=spec['outputs'],controls=BASE,nominees=CANDIDATES,panels=PANELS,
        layout=list(layout()),balanced=list(calibrated()),assignments=[list(p.probes(i)) for i in range(6)],
        order=profiles(),clocks=p.TIMES,words=WORDS,logical_ops=OPS,instructions=spec['instructions'],
        marker=q['primary'],setup_cases=q['graphs'],nodes=q['nodes'],edges=q['edges'],
        rule=dict(spec['rule'],primary_controls=3,same_command_required=True),
        previously_selected=False,count=END,continuous_result=None)
def verify():
    q=schema()
    need(sha(enc(q))==(HERE/'design137.txt').read_text('ascii').strip(),'program order and constraints')
    return q
if __name__=='__main__':
    need(sys.argv[1:] in (['--save'],['--verify']),'mode')
    if sys.argv[1]=='--save':
        with (HERE/'design137.txt').open('x',encoding='ascii',newline='\n') as f:f.write(sha(enc(schema()))+'\n')
    print('Plan only',sha(enc(verify())),END,END*WORDS)
