"""Numeric-only release check and reconstruction of the original compressed evidence."""
from pathlib import Path
import base64,sys,gzip,re,json,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scheme75 as p,audit75 as audit,record75 as rec
from scheme75 import HOME,encoded,digest,need,pin
CHUNK=114688
def name(i):return f'part{i:03d}.json.gz'
def put(k,b):
    f=HOME/k
    if f.exists():need(f.read_bytes()==b,'file exists '+k)
    else:
        with f.open('xb') as w:w.write(b)
    return digest(b)
def privacy(blob):
    raw=gzip.decompress(blob);data=json.loads(raw)
    need(encoded(data)==raw and data['complete'] is True,'exact')
    # Decoded warp payloads have 1 group byte per block, then eight relative uint32 values per warp.
    for r in data['rows']:
        obj=r['markers']
        if r['tag'] in ('t2','b2','t4','b4'):
            roles,rows=rec.decode(obj,r['warps'])
            need(all(q<=169 or q==255 for q in roles) and len(rows)==8160,'anonymous')
            del obj['data']
    fixed=set(p.LABELS+['layout','warm','measure'])
    def visit(q):
        if type(q) is list:
            for x in q:visit(x)
        elif type(q) is dict:
            for k,x in q.items():
                need(re.fullmatch(r'[a-zA-Z0-9._]+',k),'unexpected label')
                visit(x)
        elif type(q) is str:need(q in fixed or re.fullmatch('[0-9a-f]{64}',q),'unexpected text')
        elif q is not None:need(type(q) in (int,float,bool) and math.isfinite(q) and abs(q)<2**53,'bounds')
    visit(data)
    return digest(raw)
def pack(blob):
    analysis,_=audit.check(blob)
    logical=privacy(blob);parts=[]
    for left in range(0,len(blob),CHUNK):
        q=blob[left:left+CHUNK];i=len(parts)
        payload=encoded(dict(i=i,left=left,b=base64.b64encode(q).decode('ascii')))
        h=put(name(i),gzip.compress(payload,compresslevel=6,mtime=0))
        parts.append(dict(name=name(i),size=len(q),sha=digest(q),stored=h))
    note=dict(parts=parts,size=len(blob),sha=digest(blob),logical=logical)
    need(unpack(note)==blob,'roundtrip')
    print('Archive',len(parts),put('catalog75.json',encoded(note)+b'\n'))
    print('Analysis',put('analysis75.json',encoded(analysis)+b'\n'))
def unpack(note):
    need(set(note)=={'parts','size','sha','logical'} and 0<note['size']<40*2**20,'size')
    need(len(note['parts'])==(note['size']+CHUNK-1)//CHUNK,'part count')
    result=bytearray()
    for i,row in enumerate(note['parts']):
        need(set(row)=={'name','size','sha','stored'} and row['name']==name(i),'part')
        part=pin(HOME/name(i),row['stored'])
        need(len(part)<2*CHUNK,'part bounds')
        data=gzip.decompress(part);obj=json.loads(data);q=base64.b64decode(obj['b'],validate=True)
        need(data==encoded(dict(i=i,left=len(result),b=base64.b64encode(q).decode('ascii'))),'envelope')
        need(len(q)==row['size']==min(CHUNK,note['size']-len(result)) and digest(q)==row['sha'],'digest')
        result.extend(q)
    blob=bytes(result)
    need(len(blob)==note['size'] and digest(blob)==note['sha'] and privacy(blob)==note['logical'],'full data')
    return blob
if __name__=='__main__':
    need(len(sys.argv)==2,'source')
    pack(Path(sys.argv[1]).read_bytes())
