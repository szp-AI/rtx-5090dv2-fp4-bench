"""Allowlist synthetic matrix runs from the public parent and remove row labels."""
from pathlib import Path
from hashlib import sha256
import gzip,json,sys
base=Path(__file__).resolve().parent
parent_hash='a08bd42d20b4420ac121307f65f6a2d072649026dfcda6d503ca56ffe114febd'
names={'count':'sm__inst_executed_pipe_tensor.sum','eligible':'smsp__warps_eligible.sum',
    'pipe':'sm__pipe_tensor_cycles_active.sum','issue':'sm__inst_issued.sum'}
tags=('fp4','int8','h16','h32')
def need(b,why):
    if not b:raise ValueError(why)
def whole(x):
    need(type(x) in (float,int) and x==int(x) and 0<=x<2**32,'numeric field')
    return int(x)
def tick(x):
    v=whole(x)
    need(v%32==0,'time grid')
    return v//32
def read(p):
    b=p.read_bytes()
    need(sha256(b).hexdigest()==parent_hash,'parent archive')
    return json.loads(gzip.decompress(b))['captures']
def one(q):
    pm=q['pm']
    need((q['grid'],q['warps'],q['limit'],q['period'])==(170,8,400,16000),'launch')
    need(q['reason']==2 and q['overflow']==0 and q['completed']==q['populated']==len(pm)+1 and
         q.get('excluded_tensor',0)==0,'PM decode')
    last=0;bins=[]
    for row in pm:
        need(row[0]==last and 16000<=row[1]-last<=16033,'sample boundaries')
        bins.append([whole(x) for x in (row[1]-last,row[2],row[3],row[-1])])
        last=row[1]
    m=q['marker']
    need(len(m['start'])==len(m['ns'])==len(set(m['sm']))==len(m['sm'])==170,'residency')
    markers=sorted([[tick(x),*map(tick,y)] for x,y in zip(m['start'],m['ns'])])
    need(all(len(g)==129 and min(g[1:])>0 for g in markers) and markers[0][0]==0,'markers')
    return [bins,markers]
def export(path):
    d=read(path)
    for tag in tags:
        out={}
        for code,last in names.items():
            metrics=d[code]['metrics']
            need(metrics[:2]==['sm__cycles_elapsed.sum','sm__cycles_active.sum'] and metrics[-1]==last,'metric')
            seq=sorted([r for r in d[code]['rows'] if r['tag']==tag],key=lambda r:r['rep'])
            need([r['rep'] for r in seq]==list(range(3 if code=='count' else 2)),'replicates')
            out[code]=[one(r) for r in seq]
        f=base/(tag+'.json.gz')
        data=json.dumps(out,separators=(',',':'),sort_keys=True,allow_nan=False).encode()
        if not f.exists():
            with f.open('xb') as w:w.write(gzip.compress(data,mtime=0))
        need(gzip.decompress(f.read_bytes())==data,'numerical transcript '+tag)
        print(tag,sha256(f.read_bytes()).hexdigest(),len(f.read_bytes()))
if __name__=='__main__':
    need(len(sys.argv)==2,'extract.py ../k780_pm.json.gz')
    export(Path(sys.argv[1]))
