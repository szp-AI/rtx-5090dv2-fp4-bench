"""Paired timing with a fresh random choice before each held-out launch."""
from pathlib import Path
from collections import Counter
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from probe96 import HERE,ROOT,R95,anchor,digest,pin,enc,need
import probe96 as probe
R78='f40becde581e3f5d80779e3d09d2435d6547373fe1988cff271bb8ad3faa5498'
R87='4ae69a796e84bd3af0519590e45281be66b340d6f895448f9ade60b14c2a18be'
R92='9a557026d1193cf7ec933f85ccaa24033902a0dab6272f488cc5b4de3d4503c1'
PROBE='d6ce1ccd297b51d190583b603eb4e0740b375890fb5294a2744c5dd7a63639c6'
for name,h in [('r78',R78),('r87',R87),('r92',R92)]:anchor(name,h)
pin(HERE/'probe96.json',PROBE)
sys.path[:0]=[str(ROOT/v) for v in ('r78','r87','r92','r95')]
import plan78 as prior,score87,probe92,choose95,numeric95
from plan78 import d,columns
TAGS=['q0','xv32O3','a60','a61','a64','a69','c61','c69']
BASE=TAGS[:2];NEW=TAGS[2:]
MODES=['off','EATRW']
TIMES=['wall_ns','inside_ns','event_ns']
PAIRS=[[b,a] for a in NEW for b in BASE]+[['c61','a61'],['c69','a69']]
CYCLE=400
def source():
    return {k:digest((HERE/k).read_bytes()) for k in
        ['probe96.py','plan96.py','effects96.py','run96.py','study96.py']}
def layout():
    for i in range(3):
        for j,v in enumerate(TAGS):yield ('layout' if not i else 'warm',i,j,v)
def balanced(i):
    need(i in range(6),'input')
    ring=[TAGS[(3*i+v*(1+2*(i%4)))%8] for v in range(8)]
    arms=[ring[(r+offset)%8] for r in range(8) for offset in (0,2,3,4,5,7,1,6)]
    need(all(Counter(arms[j::8])==Counter(TAGS) for j in range(8)),'columns')
    return arms
def probes(i):
    # One launch of one chosen label per pair per turn. Probe labels
    # are drawn only after the preceding output was verified.
    for turn in range(24):
        step=[1,3,5,9,11,13][(turn+2*i)%6]
        for j in range(14):
            yield (turn*14+j, (i+5*turn+j*step)%14)
def profiles():
    out=[]
    for i in range(6):
        h=balanced(i)[:8]
        out.append(dict(index=3+i,mode='EATRW',tags=h+h[::-1]))
    return out
def order(bits):
    need(len(bits)==2016 and all(type(b) is int and b in (0,1) for b in bits),'assignments')
    yield from layout()
    for i in range(6):
        for j,t in enumerate(balanced(i)):yield ('plain',3+i,j,t)
        for j,p in probes(i):yield ('draw',3+i,j,PAIRS[p][bits[336*i+j]])
    for group in profiles():
        for j,k in enumerate(group['tags']):yield ('profiled',group['index'],j,k)
def arms():
    original=d.schema()['arms'];options=choose95.stored()['choices']
    out={k:original[k] for k in BASE}
    for k in NEW:
        g=options[k]
        out[k]=dict(nt=256,grid=170,blocks=1,reg=g['registers'],case=g['case'],image=g['image'],
            ptx=g['ptx'],source=g['source'],width=24,warps=1360)
    need(len({v['image'] for v in out.values()})==len(out)==8,'images')
    for v in out.values():
        need(v['grid']*v['nt']==32*v['warps'] and v['blocks']*170==v['grid'] and
            v['blocks']*v['nt']*v['reg']<=65536,'geometry')
        need(v['warps']*v['width']*65536==d.INST and d.INST*32768==d.OPS,'equal work')
    return out
def capacity(recipe,observed):
    need(set(observed)==set(TAGS),'capacity keys')
    limits={}
    for k,v in recipe['arms'].items():
        b=observed[k]
        need(type(b) is int and b==v['blocks'] and 0<b*v['nt']<=1536 and b*v['nt']*v['reg']<=65536,'capacity')
        limits[k]=b*v['nt']//32
    return limits
def schema():
    r=json.loads((ROOT/'r95/inputs95.json').read_bytes())
    numeric95.inspect(r)
    witnesses=[probe.inspect()['case']['output']]+[o['output_sha256'] for o in r['data']['samples'][1:]]
    need(len(set(witnesses))==len(witnesses)==9,'input references')
    for i in range(6):
        g=list(probes(i))
        need([j for j,_ in g]==list(range(336)) and all(sorted(p for j,p in g if j//14==r)==list(range(14)) for r in range(24)),'allocation')
    return dict(r78=R78,r87=R87,r92=R92,r95=R95,layout=PROBE,arms=arms(),tags=TAGS,outputs=witnesses,
        controls=BASE,pairs=PAIRS,order=profiles(),draws=[list(probes(i)) for i in range(6)],plain=[balanced(i) for i in range(6)],
        clocks=TIMES,metrics=columns('EATRW'),ops=d.OPS,instructions=d.INST,words=d.WORDS,
        rule=dict(threshold=95,per_test=144,contrasts=42,common=5,ns=650000,ratio='1.02244',
            tops='2311.7824',remove_in_calibration=2,random_omit=0,one_attempt=True),continuous=False)
def manifest():
    for i in (0,1):
        out=list(order([i]*2016))
        need(len(out)==len(set(out))==2520 and Counter(r[0] for r in out)==dict(layout=8,warm=16,plain=384,draw=2016,profiled=96),'labels')
    need(not probe92.sufficient(94) and probe92.sufficient(95),'threshold')
    return dict(schema_sha256=digest(enc(schema())),launches=2520,words=2520*d.WORDS,
        profile_ranges=96,exact_tensor=96*d.INST,scored=2016,duration=None)
if __name__=='__main__':print(manifest())
