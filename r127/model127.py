"""A second full boundary check. No CUDA device calls on import."""
from pathlib import Path
import hashlib,json,sys,struct
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r112').is_dir() else HERE.parent/'release'
LOCKS={60:'aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708',
       88:'606a2d86419d0a30280678563ceb0ad2d1fb3661029abb9fca881e0907873e35',
       104:'f60085cf91413e4281de8f88ba9da5bb7389e43586442c0d23141d12dc941bab',
       107:'8b903a79e63ae64c95d1849681aa1c07bb023568d6088b9d3a936022c3b3ee55',
       112:'17ca4e0cc840baaf00e33891dc7e24463c1488f9f589e503bb14a22f3b8ec883'}
def need(s,label):
    if not s:raise ValueError(label)
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def pinned():
    for k,h in LOCKS.items():
        d=ROOT/('r'+str(k))
        f=d/'SHA256SUMS'
        need(not d.is_symlink() and not f.is_symlink() and sha(f.read_bytes())==h,'index')
        for s in f.read_text('ascii').splitlines():
            u,n=s.split('  ');path=d/n
            need(n==Path(n).name and not path.is_symlink() and sha(path.read_bytes())==u,'source')
pinned()
sys.path[:0]=[str(ROOT/'r112'),str(ROOT/'r60')]
import taps112 as taps
need(taps.HERE==ROOT/'r112','lookup')
N,STAGES,WIDTH,THREADS,PAD=4177920,31,1020,256,16384
SIZE=N*4
CACHE=N*2
TAGS=STAGES*WIDTH*8
BOUND=2048
MAX_JOB=2**21
P=[4096*(j+1)//STAGES for j in range(STAGES)]
need(N==510*8192==WIDTH*THREADS*16 and taps.B==SIZE and PAD==taps.PAD and
     P[0]==132 and P[-1]==4096 and P[:-1]==[taps.prefix(i) for i in range(30)] and
     taps.ARGS==[[8*(y-x),int(i>0)] for i,(x,y) in enumerate(zip([0]+P[:-1],P))],'geometry')
def ticket(job,j,b):
    need(type(job) is int and 0<=job<MAX_JOB and type(j) is int and 0<=j<STAGES and
         type(b) is int and 0<=b<WIDTH,'ticket coordinate')
    return bytes([128+(job//128**k)%128 for k in range(3)]+[128+j,128+b%128,128+b//128,225,223])
STRIP=b''.join(bytes([0,0,0,128+j,128+b%128,128+b//128,225,223])
              for j in range(STAGES) for b in range(WIDTH))
def expected(job):
    at=ticket(job,0,0)[:3]
    out=bytearray(STRIP)
    for i,v in enumerate(at):out[i::8]=bytes([v])*(TAGS//8)
    return bytes(out)
def check_tickets(job,guard,raw):
    need(type(guard) is int and guard in (150,105),'marker')
    need(len(raw)==TAGS+2*PAD,'ticket allocation')
    pad=bytes([guard])*PAD
    need(raw[:PAD]==pad and raw[-PAD:]==pad,'tag guard')
    need(raw[PAD:-PAD]==expected(job),'stale or failed CTA')
    return sha(raw)
def policy():
    data=json.loads((ROOT/'r112/prefix112.json').read_bytes())
    need(len(data['results'])==8 and max(x['bound'] for x in data['results'])<=BOUND*4096,'integer bound')
    return dict(geometry=dict(words=N,cta=WIDTH,threads=THREADS,checks=STAGES,guard=PAD,
                body=SIZE,scratch=CACHE,tickets=TAGS),samples=N*STAGES,extra_d2h=TAGS+2*PAD,
                prefixes=P,unit_max=BOUND,score_add=0,fixture_limit=MAX_JOB,
                extra_active_bytes=STAGES*(SIZE+CACHE+4*PAD)+TAGS,
                code=sha((HERE/'verify127.cu').read_bytes()),ancestors={str(i):h for i,h in LOCKS.items()},
                gpu_timing=False)
