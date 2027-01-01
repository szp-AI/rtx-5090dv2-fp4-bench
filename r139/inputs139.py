"""Rebuild original arrays. Test marker bytes on the complete destination for each case."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base139 import HERE,ROOT,need,sha,enc,fast,plans,A,B,C,D,screen,TAGS
def seed(indices):
    import numpy as np
    need(type(indices) is list and indices and indices==sorted(set(indices)) and
         all(type(i) is int and 0<=i<fast.BODY and i%4==2 for i in indices),'varying byte')
    b=np.full(fast.BODY,123,dtype='u1')
    b[indices]=118
    b.flags.writeable=False
    return b
def choose(k,i,r,y):
    import numpy as np
    b=fast.flat(y)
    need(len(b)==fast.BODY,'body')
    if not np.any(b==123):return 123
    if not np.any(b==118):return 118
    need(k in (83,'matched','drawn') and i==0 and r==1,'layout only')
    lane=b[2::4]
    counts=np.bincount(lane,minlength=256)
    need(len(counts)==256 and min(counts)>0,'all possible third bytes')
    cells=np.flatnonzero(b==123).tolist()
    mask=seed(cells)
    need(not np.any(mask==b) and np.isfinite(mask.view('<f4')).all() and
         float(np.abs(mask.view('<f4')).min())>=1e30,'per-byte mismatch')
    return dict(patches=cells,digest=sha(memoryview(mask)),third=counts.tolist())
def build(k,folder,q):
    if k==97:return A.acquire(q[k])
    if k==96:
        source=json.loads((ROOT/'r95/inputs95.json').read_bytes())['data']
        d,rows=B.numeric95.build(folder,source['seeds'],False)
        need(enc(d)==enc(source),'R95 reference input')
        rows[0]=B.probe.acquire()
        need([sha(memoryview(y)) for _,y,_ in rows]==q[96]['outputs'],'R96 timed references')
        return rows
    if k==83:return screen.fresh83.freeze(folder)
    need(k in D.STAGES,'confirmation key')
    frozen=D.data()[k]
    result,rows=D.d.build(folder,frozen['data']['seeds'])
    need(enc(frozen)==enc(result),'R93 confirmation')
    return rows
def cases(k,data):
    for i,(ab,y,r) in enumerate(data):
        if k==97:
            yield (i,1,y)
            yield (i,32768,r)
        else:
            need(r==(32768 if i else 1),'round assignment')
            yield (i,r,y)
def describe(k,data):
    import numpy as np
    need(len(data)==(16 if k==97 else 9),'buffer count')
    inputs=[];outputs=[]
    for ab,_,_ in data:
        need(len(ab)==2,'panel and metadata')
        inputs.append([[x.nbytes,sha(memoryview(x))] for x in ab])
    for i,r,y in cases(k,data):
        picked=choose(k,i,r,y)
        outputs.append([i,r,sha(memoryview(y)),picked])
    return dict(inputs=inputs,outputs=outputs)
def compact(q):
    return {str(k):sha(enc(q[k])) for k in TAGS}
def load():
    m=HERE/'inputs139.json'
    raw=m.read_bytes()
    need(sha(raw)==(HERE/'inputs139.txt').read_text('ascii').strip(),'data lock')
    doc=json.loads(raw)
    need(enc(doc)+b'\n'==raw and doc['schema']==139 and doc['numeric_only'] is True and
        doc['work']==[864,2520,1512,2664,2664] and len(doc['assets'])==5,'byte record')
    return doc
def manifest(folder):
    q=plans()
    d={}
    for k in TAGS:
        d[str(k)]=describe(k,build(k,folder,q))
        print('Checked',k,len(d[str(k)]['outputs']),flush=True)
    return dict(schema=139,numeric_only=True,work=[864,2520,1512,2664,2664],plans=compact(q),assets=d)
def verify(q,k,data):
    d=load()
    need(d['plans']==compact(q) and describe(k,data)==d['assets'][str(k)],'physical inputs')
    return {(i,r):mask for i,r,h,mask in d['assets'][str(k)]['outputs']}
if __name__=='__main__':
    need(len(sys.argv)==3 and sys.argv[2] in ('--save','--verify'),'reference and mode')
    z=manifest(Path(sys.argv[1]).resolve(strict=True))
    if sys.argv[2]=='--save':
        data=enc(z)+b'\n'
        with (HERE/'inputs139.json').open('xb') as f:f.write(data)
        with (HERE/'inputs139.txt').open('xb') as f:f.write((sha(data)+'\n').encode('ascii'))
    need(enc(load())==enc(z),'validated plans')
    print('Host references only',sum(len(d['outputs']) for d in z['assets'].values()),'CPU')
