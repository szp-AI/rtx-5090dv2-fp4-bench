"""Precommitted scheduling for same-image synthetic transfer tests."""
from hashlib import sha256
from pathlib import Path
from collections import Counter
from struct import pack
import sys,json
HOME=Path(__file__).resolve().parent
ROOT=HOME.parent if (HOME.parent/'r61').is_dir() else HOME.parent/'release'
OLD=ROOT/'r40'
N=16
I=12552120
B=16711680
W=4177920
OPS=70093866270720
PAD=16384
ARGS={'q0':'65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30'}
M=510
SKIP=12533760
E=86080
D=6
FLIGHT=3
TAGS=('base','late','copy','both')
MANIFEST='0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39'
def need(x,m):
    if not x:raise ValueError(m)
def encode(obj):return json.dumps(obj,ensure_ascii=True,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')
def hexof(x):return sha256(x).hexdigest()
def locked(p,digest):
    need(p.is_file() and not p.is_symlink(),'file')
    raw=p.read_bytes()
    need(hexof(raw)==digest,'identity '+p.name)
    return raw
def imports():
    for directory,h in [
        ('r40','f3dd4aae2360dfb7e94aa74bd627db4fef753bdf8b0789628b19e6834c1baa4b'),
        ('r60','aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708'),
        ('r61','1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542')]:
        folder=ROOT/directory
        for line in locked(folder/'SHA256SUMS',h).decode('ascii').splitlines():
            sha,name=line.split('  ')
            need(Path(name).name==name,'file name')
            locked(folder/name,sha)
    for name,h in [
        ('r65/clients.py','385467b2cd15d38b593f7d06c08b040405c686e6358b9ebfca21977e10100f73'),
        ('r65/design.py','0b5ceedd8f8c48d7ecbcbe9b38ab436ce136bf10e61f2b026b808748cf3aba5b'),
        ('r64/power_interval.py','194d398170336292bae73f7e7b29e56d32fc6be0e77d3cc31d678f1f00f6c7e5')]:
        locked(ROOT/name,h)
    sys.path[:0]=[str(ROOT/name) for name in ('r61','r60','r64','r65','r40')]
    q0=json.loads((ROOT/'r61/host.json').read_bytes())['arms']['q0']
    need(q0['image']==ARGS['q0'] and q0['nt']==128 and q0['grid']==510,'image')
    import frames
    frames.fixtures()
    plan=json.loads(locked(OLD/'plan.json','a4aa1915d23843739a3eabecc8842fc403fbb62a59f041b4acbc64284bf9fb20'))
    key=json.loads((OLD/'lock.json').read_bytes())
    need(key['manifest']==MANIFEST and frames.plan_context(plan).hex()==key['context'],'R40 context')
    return plan,key,q0
def schedule():
    jobs=[['warm',0,k,tag,0,N] for k,tag in enumerate(TAGS)]
    for side in range(2):
        orders=[]
        for position in range(4):
            shift=position if not side else 3-position
            order=[TAGS[(x+shift)%4] for x in (0,1,3,2)]
            if side:order.reverse()
            orders.append(order)
            for tag in order:
                jobs.append(['paired',side,position,tag,N+3*N*(4*side+position),3*N])
        need(all(set(seq)==set(TAGS) for seq in zip(*orders,strict=True)),'position balance')
        need(len(Counter((a,b) for r in orders for a,b in zip(r,r[1:])))==12,'preceding tag')
    need([v[3] for v in jobs[4:20]]==[v[3] for v in jobs[20:][::-1]],'order')
    return jobs
def manifest(raw,key):
    need(hexof(raw)==key['manifest']==MANIFEST and len(raw)==E*68,'manifest')
    # Only the first 25 frames are used. The complete source manifest is locked.
    count=N+3*N*8
    ctx=bytes.fromhex(key['context'])
    read=[];pairs=[];roots=[]
    import frames
    for j in range(count//N):
        page=raw[j*1088:(j+1)*1088]
        batch=[(j*N+h,page[h*64:h*64+32],page[h*64+32:h*64+64]) for h in range(N)]
        root=frames.batch(ctx,j,batch,N)
        need(page[1056:]==root,'frame')
        read.append(hexof(page))
        pairs.extend([wire+gold for i,wire,gold in batch])
        roots.append(page[1024:1056])
    need(len(set(p[:32] for p in pairs))==len(set(p[32:] for p in pairs))==count,'unique fixtures')
    return dict(pages=read,pairs=pairs,roots=roots,context=ctx)
def identity():
    return {k:hexof((HOME/k).read_bytes()) for k in ('scheme70.py','transfer70.py','testbed70.py','inspect70.py')}
def recipe():
    p,c,arm=imports()
    return dict(orders=schedule(),image=ARGS['q0'],native=p['native_binary'],reference=MANIFEST,
        flight=3,slots=6,group=16,logical_ops=OPS,unique=400,checked_per_shot=W,
        independent_readers=5,copy=['copy','both'],deferred=['late','both'],
        gain_basis_points=100,min_wins=6,required_halves=2,continuous=False)
def bind(path,data):
    b=encode(data)+b'\n'
    if path.exists():need(path.read_bytes()==b,'pre-existing record')
    else:
        with path.open('xb') as f:f.write(b)
    return hexof(b)
if __name__=='__main__':
    q=recipe()
    print('Transport',len(q['orders']),hexof(encode(q)))
    if len(sys.argv)==2:print(bind(Path(sys.argv[1]),q))
