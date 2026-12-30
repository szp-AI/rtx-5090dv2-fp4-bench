"""Uniformly divide one q0 dot product into consecutive segments. Never discard the previous partial sum."""
from pathlib import Path
from hashlib import sha256
import sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r67').is_dir() else HERE.parent/'release'
R67='5fb222a63402d087b445e56a6d3253933eebd881bb6b2728337d698284a2c88f'
R102='7928dc923ddb56d1cfe67d644760246d4c13721e780e45b1961bc867cd72add7'
def need(v,why):
    if not v:raise ValueError(why)
def digest(b):return sha256(b).hexdigest()
def enc(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def fixed(f,h):
    need(f.is_file() and not f.is_symlink(),'source file')
    b=f.read_bytes();need(digest(b)==h,'pin '+f.name)
    return b
def seal(n,h):
    d=ROOT/n
    for line in fixed(d/'SHA256SUMS',h).decode('ascii').splitlines():
        h,k=line.split('  ')
        need(Path(k).name==k,'paths')
        fixed(d/k,h)
seal('r67',R67);seal('r102',R102)
sys.path[:0]=[str(HERE),str(ROOT/'r67'),str(ROOT/'r102')]
import design67 as base
base.packages()
from design67 import WORDS,LOGICAL,replace
U=32768
G=3352000
GRID=510
UNIT=16
BLOCKS=65536//UNIT
PER=GRID*4*16
T=PER*65536
SPLITS=(1,16,24,31,32,64)
TAGS=('q0',)+tuple('c'+str(n) for n in SPLITS)+('d1','d32')
def chain(c):
    need(type(c) is int and 1<=c<=BLOCKS,'length')
    ends=[BLOCKS*j//c for j in range(c+1)]
    # The kernel argument is half the iteration count. The second argument
    # selects a zero initial C on segment zero, then a reload of C in place.
    args=[[(b-a)*8,int(i!=0)] for i,(a,b) in enumerate(zip(ends,ends[1:]))]
    need(len(args)==c and min(n for n,r in args)>=8 and sum(n for n,r in args)==32768 and
        max(n for n,r in args)-min(n for n,r in args)<=8 and sum(r for n,r in args)==c-1,'work')
    return args
def schedule():
    return {'q0':[[32768]]}|{k:chain(int(k[1:])) for k in TAGS[1:]}
def vector(code):
    s=replace(code,'float *__restrict__ out,','float2 *__restrict__ out,')
    s=replace(s,'out+=blockIdx.x*8192;', 'out+=blockIdx.x*4096;')
    s=replace(s,'for(int h=0;h<4;h++)acc[j][h]=out[(r+8*(h/2))*64+c+h%2];','''for(int h=0;h<2;h++){
                float2 x=out[(r+8*h)*32+(c/2)];
                acc[j][2*h]=x.x;
                acc[j][2*h+1]=x.y;
            }''')
    s=replace(s,'for(int h=0;h<4;h++)out[(r+8*(h/2))*64+c+h%2]=acc[j][h];','''for(int h=0;h<2;h++)
            out[(r+8*h)*32+(c/2)]=make_float2(acc[j][2*h],acc[j][2*h+1]);''')
    return s
def source():
    original=base.programs()['q0']
    code=replace(original,'float *__restrict__ out, unsigned n)','float *__restrict__ out, unsigned n, unsigned resume)')
    code=replace(code,'(n!=1 && n!=16384 && n!=32768)','(resume>1 || (n!=1 && (!n || n>32768 || (n&7))))')
    code=replace(code,'    float acc[16][4]={};','''    float acc[16][4]={};
    if(resume){
        #pragma unroll
        for(int j=0;j<16;j++){
            int r=16*(row+j/4)+l/4,c=8*(col+j%4)+2*(l%4);
            #pragma unroll
            for(int h=0;h<4;h++)acc[j][h]=out[(r+8*(h/2))*64+c+h%2];
        }
    }''')
    a=code.index('// Compile-only');b=code.index('extern "C"')
    code=code[:a]+'// All segments use the first K128 panel. Consecutive launches share one result buffer.\n'+code[b:]
    return dict(q0=original,carry=vector(code),scalar=code)
def function(tag):
    need(tag in TAGS,'kernel tag')
    return 'q0' if tag=='q0' else ('carry' if tag[0]=='c' else 'scalar')
def layout():
    # Enumerate the producer and consumer of every word of the output tile.
    owners={}
    for w in range(4):
        for l in range(32):
            for j in range(16):
                for h in range(4):
                    row=16*(w//2*4+j//4)+l//4+8*(h//2)
                    col=8*(w%2*4+j%4)+2*(l%4)+h%2
                    key=row*64+col
                    need(0<=row<128 and 0<=col<64 and key not in owners,'collision')
                    owners[key]=[w,l,j,h]
    need(len(owners)==8192 and GRID*len(owners)==WORDS and U*T==LOGICAL,'tile')
    return digest(enc([owners[k] for k in range(8192)]))
def design():
    images=source()
    args=schedule()
    sets={k:dict(launches=len(v),iterations=[n[0]*2 for n in v],
            tensor=[n[0]*2*PER for n in v],extra_result_bytes=8*WORDS*(len(v)-1)) for k,v in args.items()}
    need(all(sum(v['tensor'])==T for v in sets.values()),'tensor work')
    return dict(device_run=False,observed_tops=None,r67=R67,r102=R102,grid=GRID,threads=128,
        tags=list(TAGS),functions={k:function(k) for k in TAGS},arguments=args,segments=sets,ownership=layout(),words=WORDS,
        tensor=T,logical=LOGICAL,ops_per_tensor=U,goal_ops_ns=G,window_budget_ns_floor=LOGICAL//G,
        sources={k:digest(v.encode('ascii')) for k,v in images.items()})
if __name__=='__main__':print(digest(enc(design())),T,LOGICAL,LOGICAL//G)