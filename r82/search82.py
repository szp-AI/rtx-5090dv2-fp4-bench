"""Enumerate traversal representatives up to independent row and column relabelling.
Only host compilation and numerical register/data-flow checks run here.
"""
from pathlib import Path
from itertools import permutations
from collections import Counter
import gzip,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import tile82 as b, registers82 as t, chains82 as a
from tile82 import need,digest,enc,HERE
COUNT=1680
BATCH=24
def canon(r,p):
    c=8//r;rr={};cc={}
    result=[]
    for z in p:
        i,j=divmod(z,c)
        result.append(rr.setdefault(i,len(rr))*c+cc.setdefault(j,len(cc)))
    return tuple(result)
def space():
    out=[]
    for r in (2,4):
        counts=Counter(canon(r,p) for p in permutations(range(8)))
        need(len(counts)==840 and set(counts.values())=={48},'classes')
        for z in sorted(counts):
            need(canon(r,z)==z and sorted(z)==list(range(8)),'representative')
            out.append((r,list(z)))
    return out
def case(r):
    return [r,'path',32,3,'-O3']
def metrics(stat,loop):
    dist=stat['distance']
    return dict(adj=stat['adjacent'],short=stat['under5'],gap=stat['shortest'],maxgap=stat['longest'],
        below8=sum(count for gap,count in dist if gap<8),
        dev=sum(count*abs(gap-8) for gap,count in dist),
        sq=sum(count*(gap-8)**2 for gap,count in dist),
        other=loop['other']+loop['pads'],renames=stat['renames'],first=stat['slots'][0][0],
        hints=stat['hints'])
def validate(i,record,items):
    r,p=items[i]
    q,x=record
    need(q['case']==case(r) and q['unit_sha256']==digest(b.source(case(r),p).encode('ascii')),'identity')
    body=t.decode(q,x)
    need(q['loop']['other']+q['loop']['pads']==len(x)-256 and q['movement']==sum(len(v)==3 for v in x)
        and sorted(set(k for k in body if not k.startswith(t.OM)))==q['others'],'controls')
    w=a.loops(q,x)
    return dict(i=i,r=r,route=p,cubin=q['cubin_sha256'],body=q['body'],src=q['unit_sha256'],
        regs=q['registers'],code=q['count'],**metrics(w,q['loop']))
def build(folder,group):
    qs,blobs,y=b.build(folder,[case(r) for r,_ in group],[p for _,p in group])
    return [[q,t.trace(q,inst)] for q,inst in zip(qs,y,strict=True)],blobs
def part(scratch,i):
    return scratch/('block%03d.json.gz'%(i//BATCH))
def read(path):
    raw=gzip.decompress(path.read_bytes())
    data=json.loads(raw);need(enc(data)==raw,'canonical')
    return data
def check(i,rows,items):
    need(len(rows)==BATCH,'block size')
    return [validate(i+k,q,items) for k,q in enumerate(rows)]
def scan(folder,scratch):
    scratch.mkdir(exist_ok=True)
    need(scratch.is_dir() and not scratch.is_symlink(),'scratch')
    items=space()
    bins=set();bodies=set()
    for i in range(0,COUNT,BATCH):
        path=part(scratch,i)
        if not path.exists():
            data,_=build(folder,items[i:i+BATCH])
            check(i,data,items)
            with path.with_suffix('.pending').open('xb') as f:
                f.write(gzip.compress(enc(data),compresslevel=6,mtime=0))
            path.with_suffix('.pending').rename(path)
        rows=check(i,read(path),items)
        bins.update(q['cubin'] for q in rows);bodies.update(q['body'] for q in rows)
        print(i+BATCH,len(bins),len(bodies),min(q['short'] for q in rows),
            max(q['gap'] for q in rows),min(q['dev'] for q in rows),flush=True)
if __name__=='__main__':
    need(len(sys.argv)==4 and sys.argv[1]=='--scan','--scan TOOL_DIR NEW_SCRATCH_DIR')
    scan(Path(sys.argv[2]),Path(sys.argv[3]))
