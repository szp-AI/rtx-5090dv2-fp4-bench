"""Reconstruct the paired issue readings. Only numerical PM data is retained."""
from pathlib import Path
import json,gzip,hashlib,sys
here=Path(__file__).resolve().parent
pm='a08bd42d20b4420ac121307f65f6a2d072649026dfcda6d503ca56ffe114febd'
def need(v,t):
    if not v:raise ValueError(t)
def extract(path):
    b=path.read_bytes()
    need(hashlib.sha256(b).hexdigest()==pm,'parent')
    issue=json.loads(gzip.decompress(b))['captures']['issue']
    need(issue['metrics'][-2:]==['sm__issue_active.sum','sm__inst_issued.sum'],'order')
    pairs=[]
    for r in issue['rows']:
        need(r['reason']==2 and r['overflow']==0 and r['completed']==r['populated']==len(r['pm'])+1,'completeness')
        x=[v[-2:] for v in r['pm']]
        need(all(int(i*4)==i*4 and int(y)==y for i,y in x),'units')
        pairs.append([[int(4*i),int(y)] for i,y in x])
    return pairs
def aggregate(pairs):
    need(len(pairs)==16 and all(len(a)>0 for a in pairs),'capture count')
    counts=[0]*4;total=0
    for rows in pairs:
        for i,y in rows:
            need(type(i) is int and type(y) is int and 0<=i<2**32 and i==y,'4I versus Y')
            counts[i%4]+=1;total+=i
    need(counts==[2581,1812,1857,1905],'quarter fractions')
    return dict(grids=len(pairs),bins=sum(counts),residues=counts,issued=total,unequal=0)
if __name__=='__main__':
    p=here/'issue.json.gz'
    if len(sys.argv)==2:
        data=extract(Path(sys.argv[1]))
        raw=json.dumps(data,separators=(',',':')).encode()
        if not p.exists():
            with p.open('xb') as f:f.write(gzip.compress(raw,mtime=0))
        need(gzip.decompress(p.read_bytes())==raw,'transcript')
    print(json.dumps(aggregate(json.loads(gzip.decompress(p.read_bytes())))))
