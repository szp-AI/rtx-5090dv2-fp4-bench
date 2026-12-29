"""Four independent q0 shots. Generate the two alternative submission strategies."""
from pathlib import Path
from hashlib import sha256
from itertools import permutations
from collections import Counter
import sys,json
HOME=Path(__file__).resolve().parent
ROOT=HOME.parent if (HOME.parent/'r61').is_dir() else HOME.parent/'release'
CENSUS=ROOT/'r65' if (ROOT/'r65').is_dir() else HOME.parent/'census65'
WORDS=510*8192
LOGICAL=WORDS*2*128*65536
SHOTS=4
STRIDE=16744448
LABELS=('q0','single','grid','loop')
METRICS=('wall_ns','event_ns','with_checks_ns')
def need(s,m):
    if not s:raise ValueError(m)
def encoded(x):
    return json.dumps(x,allow_nan=False,sort_keys=True,separators=(',',':')).encode('ascii')
def digest(b):return sha256(b).hexdigest()
def pin(path,sha):
    need(path.is_file() and not path.is_symlink(),'file '+path.name)
    data=path.read_bytes()
    need(digest(data)==sha,'dependency '+path.name)
    return data
def packages():
    for name,sha in [
        ('r60','aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708'),
        ('r61','1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542')]:
        root=ROOT/name
        for line in pin(root/'SHA256SUMS',sha).decode('ascii').splitlines():
            h,file=line.split('  ')
            need(file==Path(file).name,'path')
            pin(root/file,h)
    sys.path[:0]=[str(ROOT/'r61'),str(ROOT/'r60')]
def replace(x,a,b):
    need(x.count(a)==1,'template')
    return x.replace(a,b)
def programs():
    packages()
    base=pin(ROOT/'r61/q0.cu','3966b6d90dfb73cfc9e13bb72b591bf194e87da048c22e621e614cb7be2fecf3').decode('ascii')
    marker='    panels+=blockIdx.x*3*16*32; desc+=blockIdx.x*9; out+=blockIdx.x*8192;'
    # single and grid share one binary and one function handle.
    grid=replace(base,'gridDim.x!=510','(gridDim.x!=510 && gridDim.x!=2040)')
    grid=replace(grid,marker,marker[:-1]+'+(blockIdx.x/510u)*8192u;')
    # Each CTA loops over its own four distinct tiles. Accumulators are reset
    # independently. Separate guard regions delimit each output even here.
    loop=replace(base,'__restrict__ panels, const u *__restrict__ desc,',
                      '__restrict__ abase, const u *__restrict__ mbase,')
    loop=replace(loop,'__restrict__ out, unsigned n)','__restrict__ cbase, unsigned n)')
    loop=replace(loop,marker,'''    #pragma unroll 1
    for(unsigned job=0;job<4;++job){
    unsigned tile=blockIdx.x+job*510u;
    const Q *panels=abase+tile*3*16*32;
    const u *desc=mbase+tile*9;
    float *out=cbase+tile*8192u+job*8192u;''')
    need(loop.endswith('}\n'),'trailing newline')
    loop=loop[:-2]+'    }\n}\n'
    return dict(q0=base,unified=grid,repeat=loop)
def config(label):
    return {'q0':['q0',4,510,1],'single':['unified',4,510,1],
            'grid':['unified',1,2040,1],'loop':['repeat',1,510,4]}[label]
def layout():
    proof={}
    for label in LABELS:
        fn,launches,blocks,trips=config(label)
        ids=[]
        for i in range(launches):
            for j in range(blocks):
                for k in range(trips):
                    tile=510*(i+k)+j
                    job=i+k+j//510
                    base=(i*STRIDE)//4+(j+510*k)*8192+(k+j//510)*8192
                    need(base==job*(STRIDE//4)+8192*(tile%510) and job==tile//510,'boundary')
                    ids.append(tile)
        need(sorted(ids)==list(range(2040)),'work mapping')
        proof[label]=[fn,launches,blocks,trips,digest(encoded(ids))]
    owners=[]
    for tid in range(128):
        w,l=divmod(tid,32)
        for j in range(16):
            for h in range(4):
                r=16*(4*(w//2)+j//4)+l//4+8*(h//2)
                c=8*(4*(w%2)+j%4)+2*(l%4)+(h%2)
                owners.append(r*64+c)
    need(sorted(owners)==list(range(8192)),'warp ownership')
    return dict(images=proof,within_tile=digest(encoded(owners)),words=len(owners)*2040)
def schedule():
    rows=[]
    for i in range(2):
        for p,tag in enumerate(LABELS):rows.append(['layout' if i==0 else 'warm',i,-1,p,tag])
    forward=[]
    for index,tail in enumerate(permutations(LABELS[1:]),2):
        a=LABELS[:1]+tail
        for turn in range(4):
            for tag in a[turn:]+a[:turn]:forward.append([index,tag])
    for direction,order in enumerate([forward,forward[::-1]]):
        for pos,(index,tag) in enumerate(order):rows.append(['measure',index,direction,pos,tag])
        levels=Counter(tuple(y[1] for y in order[i:i+4]) for i in range(0,96,4))
        need(levels==Counter(permutations(LABELS)),'permutation coverage')
        for x in range(2,8):
            for pos in range(4):
                need(Counter(tag for j,tag in order[pos::4] if j==x)==Counter(LABELS),'position')
    need(len(rows)==200 and [r[4] for r in rows[8:104]]==[r[4] for r in rows[104:][::-1]],'mirror')
    return rows
def seeds():
    return [[str(int.from_bytes(sha256(f'dv2/67/ref/{i}/{j}'.encode('ascii')).digest()[:8],'little')|2**63)
             for j in range(8)] for i in range(4)]
def protocol():
    code=programs()
    return dict(grid=layout(),sources={t:digest(s.encode('ascii')) for t,s in code.items()},
        schedule=schedule(),trials=seeds(),batch_words=SHOTS*WORDS,full_ops=LOGICAL*SHOTS,
        warm_batches=4,layout_batches=4,timed_batches=192,labels=list(LABELS),
        rate_floor='2311.7824',ratio_floor='1.02244',continuous=False,device_claim=None)
if __name__=='__main__':
    v=protocol()
    print(digest(encoded(v)),v['batch_words'],v['full_ops'],len(v['schedule']))
