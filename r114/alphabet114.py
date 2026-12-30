"""Choose a host poison byte before the final values exist. Fixed synthetic R107 input lists only."""
from pathlib import Path
import hashlib,sys,json,struct,random
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r112').is_dir() else HERE.parent/'release'
LOCKS={'r107':'8b903a79e63ae64c95d1849681aa1c07bb023568d6088b9d3a936022c3b3ee55',
       'r112':'17ca4e0cc840baaf00e33891dc7e24463c1488f9f589e503bb14a22f3b8ec883'}
def need(v,t):
    if not v:raise ValueError(t)
def enc(v):return json.dumps(v,allow_nan=False,sort_keys=True,separators=(',',':')).encode('ascii')
def sha(b):return hashlib.sha256(b).hexdigest()
def verify(d,h):
    def checked(k,ref):
        f=d/k
        need(Path(k).name==k and f.is_file() and not f.is_symlink(),'file')
        b=f.read_bytes()
        need(sha(b)==ref,'source '+k)
        return b
    for row in checked('SHA256SUMS',h).decode('ascii').splitlines():
        key,k=row.split('  ');checked(k,key)
for n,h in LOCKS.items():verify(ROOT/n,h)
sys.path[:0]=[str(HERE),str(ROOT/'r107'),str(ROOT/'r112')]
import fresh107 as f,taps112 as t
PAD=t.PAD
TOKEN=0x11
FOLDS=t.FOLDS
def weights(seed):
    r=random.Random(seed)
    rows=[]
    for _ in range(2):
        v=r.choices([-2,-1,1,2],k=64)
        if not sum(abs(x)==2 for x in v)%2:v[-1]=1 if abs(v[-1])==2 else -2
        rows.append(v)
    return rows
def frequencies(row):
    need(len(row)==64 and all(type(x) is int and 1<=abs(x)<=2 for x in row),'weights')
    values=[sum(x*(-1 if (u&v).bit_count()%2 else 1) for v,x in enumerate(row)) for u in range(64)]
    need(all(abs(x)%2 and abs(x)<128 for x in values),'odd')
    return sorted(set(map(abs,values)))
def universe():
    decks=json.loads((ROOT/'r107/decks107.json').read_bytes())['decks'];out=[]
    for item in decks:
        plan=item['plan'];f.validate_plan(plan)
        need(sha((ROOT/'r40/engine.py').read_bytes())==plan['host_source'] and
             sha((ROOT/'r40/host.c').read_bytes())==plan['native_source'],'generator')
        w=weights(plan['seed']);a,b=map(frequencies,w)
        out.append(dict(source=item['manifest'],weights=w,left=a,right=b,absolute=sorted(set(a+b))))
    need(len(out)==2,'decks')
    return out
def primary(xs):
    return sorted([s*x for x in xs for s in (-1,1)])
def step_bytes(xs,j):
    need(1<=j<=30,'intermediate')
    w=j*4096//31
    return b''.join(struct.pack('<f',u*4*w) for u in primary(xs))
def remaining(xs):
    return set(range(256))-{0x96,0x69}-set(b''.join(step_bytes(xs,k) for k in range(1,31)))
def plan():
    decks=universe()
    values=sorted(set.union(*(set(row['absolute']) for row in decks)))
    spare=sorted(remaining(values))
    need(len(values)==17 and max(values)==41 and len(spare)==14 and spare[0]==TOKEN,'fresh inputs')
    need(not remaining(range(1,128,2)),'specialization')
    steps=[t.prefix(k) for k in range(30)]
    need(steps==[(k+1)*4096//31 for k in range(30)],'steps')
    trials=[t.size(m) for m in FOLDS]
    return dict(inputs=decks,locks=LOCKS,absolute=values,unused=spare,token=TOKEN,units=steps,
        per_step=[sha(step_bytes(values,k)) for k in range(1,31)],possible_final=[x*16384 for x in primary(values)],
        end_markers=[0x96,0x69],shots=2*f.L,intermediate_words=30*t.WORDS*t.P,
        return_sizes=trials,all_odd_has_common_byte=False,hardware=False,requires_observed_output=False)
def validate():
    b=(HERE/'domain114.json').read_bytes()
    need(b==enc(plan())+b'\n','domain')
    return sha(b)
if __name__=='__main__':
    need(sys.argv[1:] in (['--write'],['--verify']),'mode')
    if sys.argv[1]=='--write':
        with (HERE/'domain114.json').open('xb') as out:out.write(enc(plan())+b'\n')
    print('CPU only, frozen byte domain',validate())
