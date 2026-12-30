"""Synthetic conformance tests and twelve R57 controls. No device access."""
from itertools import combinations,combinations_with_replacement,product,accumulate
from collections import defaultdict,Counter
from pathlib import Path
import gzip,sys,hashlib,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from marked_clock import W,MASS,UNIT,GRID,series,screen,enc,digest
from shift_set import require,offsets,inside
FILES={'fp4':'9c57a22cc2833e4156e29742d161eef3ee35165e86dcb235013fcb53ff3dda2b',
       'int8':'4ef93cb9f1e7763a136e4b0b5d43388d6e957b09714b9e873687b53d81fb6a0b',
       'h16':'60e7f7cd00ad30c9e42a75ec9297f4a1a74ac9651b5a396134184fb8ba24b4aa',
       'h32':'a6eacef1229f3f27968a88141b06829820300bfa59677d80a1a3e5f26cae4ffe'}

def direct(parts,t,unit):
    # Exhaust every individual unit's destination, including split jobs.
    # No matching algorithm or prefix test is used to generate the oracle.
    out=defaultdict(set)
    cells=[p for p in parts for i in range(unit)]
    for choice in product(range(3),repeat=len(cells)):
        lo=max(t[i]-e for i,(s,e) in zip(choice,cells))
        hi=min(t[i+1]-s for i,(s,e) in zip(choice,cells))
        if lo<hi:out[tuple(choice.count(i) for i in range(3))].add((lo,hi))
    return out

def tiny():
    cases=enumerated=0
    hist=Counter();stamp=hashlib.sha256()
    for t in ((-1,0,2,4),(0,1,2,3)):
        for n in (2,3):
            for parts in combinations_with_replacement(combinations(range(-1,4),2),n):
                for unit in (1,2):
                    oracle=direct(parts,t,unit)
                    mass=n*unit;enumerated+=3**mass
                    for x in range(mass+1):
                        for y in range(mass+1-x):
                            v=(x,y,mass-x-y)
                            q=offsets(parts,t,v,unit)
                            choices=sorted(oracle[v])
                            spans=[]
                            for a,b in choices:
                                if not spans or a>=spans[-1][1]:spans.append([a,b])
                                else:spans[-1][1]=max(b,spans[-1][1])
                            require(q['ranges']==spans and
                               q['single_map']==(tuple(q['prefix']) in oracle[v]),'brute force')
                            for d in range(-10,11):
                                require(inside(spans,d)==any(2*a<d<2*b for a,b in choices),'boundaries')
                            cases+=1;hist[q['state']]+=1
                            stamp.update(enc([t,parts,unit,v,q])+b'\n')
    return dict(cases=cases,maps=enumerated,states=dict(hist),digest=stamp.hexdigest())

CONFIG=['normal','at32','entry','exit','unsynced','late','late_t2','split','one_point',
        'vary','none','prior','limited']
def case(n,mode):
    require(mode in CONFIG,'variant')
    t,v=series(n)
    length=n*GRID//4
    rows=[[i*length,i*length+32,(i+1)*length-32,(i+1)*length] for i in range(4) for _ in range(W//4)]
    tag='t2' if mode in ('unsynced','late_t2') else 'b2'
    changed=0
    if mode in ('at32','entry','unsynced'):
        delay=64 if mode=='at32' else 96
        rows[2][:2]=[delay,delay+32];changed=1
    elif mode=='exit':
        rows[2][2:]=[length+64,length+96];changed=1
    elif mode in ('late','late_t2'):
        changed=W//4
        for r in rows[:changed]:r[1]=640000
    elif mode in ('split','one_point','vary','none','limited'):
        margin={'one_point':0,'vary':-32000}.get(mode,32000)
        changed=sum(v[16:176+int(mode=='none')])//UNIT+1
        for r in rows[:changed]:
            r[1:3]=[15*GRID+margin,175*GRID-margin]
    info=screen(tag,rows,t,v,prior=mode!='prior',limit=1 if mode=='limited' else 8191)
    return dict(n=n,mode=mode,tag=tag,changed=changed,**info)

def verify_special(rows):
    for q in rows:
        name=q['mode'];result=q['inner'];special=name in ('late','late_t2')
        require(q['outer']['single_map'] and q['outer']['ranges']==[[0,320000]],'outer control')
        expected={'split':[[32000,128000],[192000,288000]],
                  'one_point':[[32,160000],[160000,319968]],
                  'none':[],'limited':None}.get(name,[] if special else [[32,319968]])
        radius={'at32':16,'entry':32,'exit':32,'limited':None,'none':32001}.get(name,160017 if special else 0)
        require(result['ranges']==expected and q['relaxation']['joint_ns']==radius,'sensitivity')
        require(result['single_map']==(not special and name not in ('split','one_point','none','limited','vary')),'fixed')
        keep=name not in ('entry','exit','none','prior') and not special
        require(q['joint_possible'] is (None if name=='limited' else keep),'joint')
        require(q['fixed_map_eligible']==(keep and result['single_map']),'fixed screen')

def controls(folder):
    out=[]
    for tag,h in FILES.items():
        blob=(Path(folder)/(tag+'.json.gz')).read_bytes()
        require(digest(blob)==h,'R57')
        for j,(bins,g) in enumerate(json.loads(gzip.decompress(blob))['count']):
            spans=[]
            for data in g:
                ts=list(accumulate(x*32 for x in data))
                spans.extend(zip(ts,ts[1:]))
            axis=list(accumulate((r[0] for r in bins),initial=0))
            q=offsets(spans,axis,[r[3] for r in bins],16384)
            require(q['state']=='fixed' and len(spans)==21760,'historical controls')
            out.append([tag,j,q['ranges'][0]])
    require(len(out)==12,'historical coverage')
    return out

def negative():
    args=([(0,1)],[0,1],[1],1)
    tests=0
    for i,v in enumerate(([[],[(0,0)],[(1,0)],[(False,2)]],[[0,0],[0],[0,True],[0,2,3]],
                         [[2],[True],[0.5],[-1]],[0,-1,True,1.5])):
        for x in v:
            try:offsets(*args[:i],x,*args[i+1:])
            except ValueError:tests+=1
            else:raise ValueError('bad input accepted')
    return tests

def build(folder):
    panel=[case(n,k) for n in (768,804) for k in CONFIG]
    verify_special(panel)
    return dict(schema='real-offset-tests-1',synthetic=panel,mass=MASS,
                archived=controls(folder),tiny=tiny(),negative=negative(),new_device_runs=0)
if __name__=='__main__':
    require(len(sys.argv)==3 and sys.argv[1] in ('--write','--verify'),'arguments')
    data=build(sys.argv[2])
    f=HERE/'clock_cases.json';raw=enc(data)+b'\n'
    if sys.argv[1]=='--write':
        with f.open('xb') as stream:stream.write(raw)
    require(f.read_bytes()==raw,'test report')
    print(data['tiny'],len(data['synthetic']),data['negative'],len(data['archived']))
