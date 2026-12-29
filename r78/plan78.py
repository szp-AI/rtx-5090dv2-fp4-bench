"""Same c8x64 image, three shared-memory reservations, plus a q0 control."""
from pathlib import Path
import sys
from collections import Counter
from itertools import permutations
from hashlib import sha256
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r71').is_dir() else HERE.parent/'release'
R71='c2a353002cd65bdf17ee9bb1fd36e8d650a11b6d969d6898de70e2fc5279ad57'
def pin(f,h):
    if not f.is_file() or f.is_symlink() or sha256(f.read_bytes()).hexdigest()!=h:raise ValueError('r71')
    return f.read_bytes()
for line in pin(ROOT/'r71/SHA256SUMS',R71).decode('ascii').splitlines():
    h,k=line.split('  ')
    if Path(k).name!=k:raise ValueError('file name')
    pin(ROOT/'r71'/k,h)
sys.path.insert(0,str(ROOT/'r71'))
import plan71 as earlier
from plan71 import need,digest,enc,d,phase,columns,order
BASE='c8x64'
IMAGE='2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2'
TAGS=['q0','free','level','half']
SETTINGS={'q0':0,'free':0,'level':14*1024,'half':29*1024}
LIMITS={'q0':3,'free':6,'level':6,'half':3}
MODES=['off','EATRW']
def program(t):
    need(t in TAGS,'tag')
    return 'q0' if t=='q0' else BASE
def sources():
    return {k:digest((HERE/k).read_bytes()) for k in ['plan78.py','run78.py','paired78.py','study78.py']}
def sequence():
    out=[]
    # Four rotations per input. The order of the on/off groups alternates.
    order=list(permutations(TAGS[1:]))
    for turn in range(4):
        for j in range(6):
            i=(j+turn)%6
            ring=[TAGS[0],*order[i]]
            mode=j%2
            slots=[]
            for k in range(4):
                slots.extend(ring[(turn+k+x)%4] for x in [0,1,3,2])
            need(Counter((slots[k],slots[k+1]) for k in range(16) if k%4!=3)==
                 Counter(permutations(TAGS,2)),'predecessors')
            for bit in (mode,1-mode):
                out.append(dict(index=i+3,turn=turn,mode=MODES[bit],tags=slots))
    need(len(out)==48,'groups')
    for i in range(3,9):
        need(Counter(g['mode'] for g in out[::2] if g['index']==i)==Counter({'off':2,'EATRW':2}),'block order')
    for mode in MODES:
        for i in range(3,9):
            group=[v for v in out if v['index']==i and v['mode']==mode]
            need(len(group)==4 and {v['turn'] for v in group}==set(range(4)),'input')
            need(all(Counter(g['tags'][s] for g in group)==Counter(TAGS) for s in range(16)),'every position')
        for j in range(4):
            orders=[tuple(g['tags'][4*j:4*j+4]) for g in out if g['mode']==mode]
            need(Counter(orders)==Counter(permutations(TAGS)),'order coverage')
    return out
def schema():
    q=d.schema();a=q['arms'][BASE]
    need(a['image']==IMAGE and a['reg']==40 and a['nt']==256 and a['grid']==1020,'image')
    need(q['arms']['q0']['grid']==510,'reference')
    return dict(data=q['data'],arms={k:q['arms'][k] for k in ('q0',BASE)},instructions=d.INST,ops=d.OPS,words=d.WORDS,
        shared=SETTINGS,limits=LIMITS,order=sequence(),r71=R71,metrics=columns('EATRW'),tags=TAGS,
        primary=['half','level'],control=['level','free'],clocks=['event_ns','wall_ns','inside_ns'],
        comparison='permitted capacity, active warps and unprofiled times are separate',duration=None,
        screening=dict(min_TOPS='2311.7824',min_ratio='1.02244',wins=5,omit_one=True))
def schedule(q):
    for i in range(3):
        for j,t in enumerate(TAGS):yield ('warm' if i else 'layout',i,j,t)
    for group in q['order']:
        for side in range(3):
            for j,t in enumerate(group['tags']):yield phase(group['mode'],side),group['index'],j,t
def manifest():
    q=schema();rows=list(schedule(q));count=Counter(r[0] for r in rows)
    need(count==dict(layout=4,warm=8,plain=1920,profiled=384),'volume')
    return dict(schema_sha256=digest(enc(q)),launches=len(rows),total_words=len(rows)*d.WORDS,
       profiles=384,expected_tensor=d.INST*384,duration=None)
if __name__=='__main__':print(enc(manifest()).decode())
