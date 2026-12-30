"""Compare launch bounds, staging order and accumulation strategy in host compilation."""
from pathlib import Path
from collections import Counter
from math import gcd
import json,sys,re,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import build84 as b
from build84 import HERE,digest,need,enc
def cases():
    for fam in ['classic','running','temporary']:
        size=8 if fam=='classic' else 7
        for turn in range(size):
            for stride in range(1,size):
                if gcd(stride,size)!=1:continue
                order=[(turn+i*stride)%size for i in range(size)]
                for u in [1,2]:
                    for cap in ([1] if fam=='running' else [1,2]):
                        for flag in ['-O1','-O3']:
                            yield [fam,order,u,cap,flag]
def source(rec):
    fam,order,unroll,cap,flag=rec
    need(fam in ('classic','running','temporary') and cap in (1,2),'family')
    x=b.source([int(fam!='classic'),order,unroll,flag])
    if cap==2:x=x.replace('256,1)','256,2)')
    if fam=='temporary':
        x=x.replace('#define TERMCOUNT 7','#define TERMCOUNT 4').replace('#define SEVEN 1','#define SEVEN 0')
        piece='\n                '.join(b.FAST[i] for i in order)
        need(x.count(piece)==1,'body')
        tile=piece.replace('sums[','v[').replace('][j]',']')
        xt='X v[7]={};\n                '+tile+"""
                sums[0][j]=plus(sums[0][j],plus(plus(v[0],v[3]),minus32(v[6],v[4])));
                sums[1][j]=plus(sums[1][j],plus(v[2],v[4]));
                sums[2][j]=plus(sums[2][j],plus(v[1],v[3]));
                sums[3][j]=plus(sums[3][j],plus(minus32(v[0],v[1]),plus(v[2],v[5])));"""
        x=x.replace(piece,xt)
    return x
def observe(rec,z):
    fam,_,u,_,_=rec['spec']
    edges=[(int(v[1],16),k) for k,op in z.items()
           if (v:=re.search(r'\bBRA(?:\.U)? (?:!?UP[0-9]+, )?(0x[0-9a-f]+)$',op)) and int(v[1],16)<k]
    need(len(edges)==(3-u),'back edges')
    lo,hi=max(edges,key=lambda q:q[1]-q[0])
    inner=set()
    for x,y in edges:
        need(lo<=x<y<=hi,'nesting')
        if (x,y)!=(lo,hi):inner=set(range(x,y+16,16))
    need((len(inner)>0)==(u==1),'inner trip')
    body=[z[i] for i in range(lo,hi+16,16)]
    ex=[z[i] for i in range(lo,hi+16,16) for _ in range(2 if i in inner else 1)]
    type_count=Counter(s[0] for op in ex if (s:=re.search(r'IMMA[.]16832[.][US]8[.][US]8',op)))
    expected={'IMMA.16832.U8.U8':80} if fam=='classic' else {
        'IMMA.16832.U8.U8':30,'IMMA.16832.S8.U8':20,'IMMA.16832.U8.S8':20}
    need(dict(type_count)==expected and not any('IMMA.' in op for k,op in z.items() if k<lo or k>hi),'counts')
    moves=sum('LDL' in p or 'STL' in p for p in z.values())
    need(sum('SHFL.BFLY' in p for p in ex)==1 and sum('BAR.SYNC' in op for op in z.values())==1,'fold exchange')
    return dict(**rec,edges=sorted([x,y] for x,y in edges),sites=len(body),expanded=len(ex),
        mma=dict(type_count),local=moves,load64=sum('LDG.E.64' in s for s in ex),
        load128=sum('LDG.E.128' in s for s in ex),slots=len(z),
        stationary=not(moves or rec['stack'] or rec['loads'] or rec['stores']),
        text=digest('\n'.join(z.values()).encode('ascii')),loop=digest('\n'.join(body).encode('ascii')))
def build(folder,specs):
    q,bins,ops=b.compile_set(folder,specs,source)
    return [observe(r,z) for r,z in zip(q,ops,strict=True)],bins

def scan(folder,home):
    home.mkdir(exist_ok=True)
    need(home.is_dir() and not home.is_symlink(),'work folder')
    specs=list(cases())
    need(len(specs)==760,'design')
    for i in range(0,len(specs),20):
        f=home/('group%02d.json'%(i//20))
        if not f.exists():
            rows,_=build(folder,specs[i:i+20])
            tmp=f.with_suffix('.tmp')
            with tmp.open('xb') as h:h.write(enc(rows))
            tmp.rename(f)
        z=json.loads(f.read_bytes())
        need([x['spec'] for x in z]==specs[i:i+20] and enc(z)==f.read_bytes(),'batch')
        for q in z:need(q['unit_sha256']==digest(source(q['spec']).encode('ascii')),'source')
        print(i+20,z[-1]['spec'][0],sum(q['stationary'] for q in z),min(q['expanded'] for q in z),flush=True)
if __name__=='__main__':
    need(len(sys.argv)==4 and sys.argv[1]=='--scan','--scan TOOL_DIR SCRATCH')
    scan(Path(sys.argv[2]).resolve(strict=True),Path(sys.argv[3]))
