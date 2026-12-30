"""Same image, four instrumentation modes, paired controls for PM tax."""
from pathlib import Path
from itertools import permutations
from collections import Counter
import hashlib,sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r75').is_dir() else HERE.parent/'release'
R65='d6b08612aa6c132d644aeee5bf79e39423edcdbbf25276089f817708991f3fb9'
R75='4796013704d116eb441b8f6b32b885bd5958770a400c1ce4a114e577c9b49821'
R102='7928dc923ddb56d1cfe67d644760246d4c13721e780e45b1961bc867cd72add7'
PM='d8bec627d1a8b796e13dce4bda5fe8e45094c4005df1f56372c2ee5550f2b52e'
def need(t,why):
    if not t:raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def enc(d):return json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def seal(folder,index):
    def file(k,h):
        p=ROOT/folder/k
        need(Path(k).name==k and p.is_file() and not p.is_symlink(),'flat')
        b=p.read_bytes();need(digest(b)==h,'source '+k)
        return b
    for line in file('SHA256SUMS',index).decode().splitlines():
        h,name=line.split('  ');file(name,h)
seal('r65',R65);seal('r75',R75);seal('r102',R102)
sys.path[:0]=[str(HERE),str(ROOT/'r75'),str(ROOT/'r102'),str(ROOT/'r65')]
import scheme75 as s,audit75
from scheme75 import LOGICAL,STRIDE,WORDS,SHOTS,WARPS,THRESHOLD
import match102
NAMES=['sm__cycles_elapsed','sm__cycles_active','sm__inst_executed_pipe_tensor','sm__inst_issued']
METRICS=[x+'.sum' for x in NAMES]
TAGS=['t2','u2','b2','s2']
CREDIT=32768
BATCH=4*LOGICAL
PER=1048576
TOTAL=PER*WARPS
PERIOD=160000
MAXIMUM=512000
DURATION=165
WINDOWS=[500000,900000,1000000,2000000,5000000,10000000,15000000,20000000]
PADS=[0,1024,16000]
SLABS=[(1,10),(10,25),(25,50),(50,75),(75,90),(90,99)]
def schedule():
    rows=[];groups=[]
    for i in range(2):
        for j,k in enumerate(TAGS):rows.append(['warm' if i else 'layout',i,-1,j,k])
    cases=list(permutations([1,2,3]))
    for cycle in range(4):
        for j in range(6):
            k=(j+cycle)%6
            sequence=[TAGS[(cycle+x)%4] for x in [0,*cases[k]]]
            groups.append(tuple(sequence))
            for pos,tag in enumerate(sequence):
                for t in range(3):rows.append(['pm' if t==1 else 'plain',k+2,cycle,3*pos+t,tag])
    need(Counter(groups)==Counter(permutations(TAGS)),'permutations')
    need(len(rows)==len(set(map(tuple,rows)))==296 and rows[9][-1]=='t2','size')
    for i in range(2,8):
        mid=[r for r in rows if r[0]=='pm' and r[1]==i]
        need(Counter((r[3]//3,r[4]) for r in mid)==Counter((k,t) for k in range(4) for t in TAGS),'positions')
    return rows
def plan():
    controls,info=audit75.controls()
    need(WARPS==8160 and TOTAL==8556380160 and TOTAL*CREDIT==BATCH and WORDS==4177920,'equal work')
    return dict(r65=R65,r75=R75,r102=R102,helper=PM,program=info['images']['paired']['image'],
        arms={k:list(s.spec(k)) for k in TAGS},schedule=schedule(),shot_assignments=controls['assignments'],
        metrics=METRICS,period=PERIOD,max_period=MAXIMUM,duration_ms=DURATION,tensor=TOTAL,ops=BATCH,
        shots=SHOTS,words=SHOTS*WORDS,warps=WARPS,tensor_each=PER,first_validated=True,
        pm_rows=96,paired_rows=192,quantile_rule='lower half floor, upper half reflected',slabs=[list(x) for x in SLABS],start_windows=WINDOWS,pads=PADS,
        slow_ns=THRESHOLD,continuous=None,trigger='GPU_TIME_INTERVAL',frequency_control=False,
        primary='t2 and u2 paired measurements',secondary='b2 and s2 paired measurements')
def sources():
    return {k:digest((HERE/k).read_bytes()) for k in ('plan103.py','measure103.py','align103.py','audit103.py')}
if __name__=='__main__':
    q=plan();print(digest(enc(q)),len(q['schedule'])*q['words'],q['pm_rows']*TOTAL)