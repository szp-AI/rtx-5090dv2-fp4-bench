"""Encode the arithmetic dependence trace as register numbers and loop controls."""
from pathlib import Path
import sys,json,gzip,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
import tile82 as b
from tile82 import HERE,need,digest,enc
HASH='1ab7ddf66408d2866d4e9a5112a55f8ea86fbb1f2cc57c114e2e5de88011a761'
def catalog():
    d=json.loads(b.pin(HERE/'catalog82.json',HASH))
    need([q['case'] for q in d]==b.cases() and len(d)==96,'matrix')
    return d
OM='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X '
def controls(q):
    return ['@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ',
        'UIADD3 UR4, UPT, UPT, UR4, '+hex(q['case'][2])+', URZ',
        'UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT',
        'BRA.U UP0, '+hex(q['loop']['start'])]
def trace(q,body):
    labels=controls(q)
    out=[]
    for inst in body:
        if inst in labels:
            out.append([labels.index(inst)])
            continue
        if inst.startswith(OM):
            vals=inst[len(OM):].split(', ')
            need(len(vals)==8 and vals[6:]==['URZ','0x0'],'selector')
            fields=vals[:6]
        else:
            need(inst.startswith('MOV '),'unsupported op')
            fields=inst[4:].split(', ');need(len(fields)==2,'copy')
        need(all(re.fullmatch(r'R\d+(?:\.reuse)?',v) for v in fields),'register')
        ix=[int(v[1:].split('.')[0]) for v in fields]
        mask=sum(1<<i for i,v in enumerate(fields) if v.endswith('.reuse'))
        out.append(ix+[mask])
    return out
def decode(q,rows):
    labels=controls(q);body=[]
    for r in rows:
        need(type(r) is list and len(r) in (1,3,7) and all(type(v) is int and v>=0 for v in r),'encoding')
        if len(r)==1:
            need(r[0]<len(labels),'ctl')
            body.append(labels[r[0]])
        else:
            *ops,mask=r
            need(mask%2==0 and mask<1<<len(ops) and max(ops)<q['registers'],'operand fields')
            spec=', '.join('R'+str(k)+('.reuse' if mask&(1<<i) else '') for i,k in enumerate(ops))
            body.append(('MOV '+spec) if len(ops)==2 else (OM+spec+', URZ, 0x0'))
    need(digest('\n'.join(body).encode('ascii'))==q['body'],'instruction text')
    return body
def read():
    raw=gzip.decompress((HERE/'core82.json.gz').read_bytes())
    data=json.loads(raw)
    need(len(data)==96 and enc(data)==raw,'canonical')
    return data
def main(folder):
    meta=catalog();ops=b.replay(folder)
    traces=[trace(q,body) for q,body in zip(meta,ops,strict=True)]
    for q,t,y in zip(meta,traces,ops,strict=True):need(decode(q,t)==y,'decoding')
    path=HERE/'core82.json.gz'
    if not path.exists():
        with path.open('xb') as f:f.write(gzip.compress(enc(traces),mtime=0))
    need(read()==traces,'frozen trace')
    print(len(meta),sum(len(q) for q in traces),digest(path.read_bytes()))
if __name__=='__main__':
    need(len(sys.argv)==2,'compiler directory')
    main(Path(sys.argv[1]))
