"""Two held-out CPU data sets, numerically independent of the earlier screen."""
from pathlib import Path
from hashlib import sha256
import sys,json,os
for var in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[var]='1'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r86').is_dir() else HERE.parent/'release'
R86='db9e8f612469d50590c413b0f6f9cd87aff5e71ad55c6138fd146225eea7f3e0'
def need(x,s):
    if not x:raise ValueError(s)
def enc(x):return json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
def digest(b):return sha256(b).hexdigest()
def pin(f,h):
    need(f.is_file() and not f.is_symlink(),'file')
    b=f.read_bytes()
    need(digest(b)==h,f.name)
    return b
def check(r,h):
    for line in pin(ROOT/r/'SHA256SUMS',h).decode('ascii').splitlines():
        code,name=line.split('  ')
        need(Path(name).name==name,'path')
        pin(ROOT/r/name,code)
check('r86',R86)
sys.path.insert(0,str(ROOT/'r86'))
import layout86 as a
OLD=a.sources()
sys.path.insert(0,str(ROOT/'r60'))
import verify510 as v
STAGES=('matched','drawn')
def verify(doc):
    need(set(doc)==set(STAGES),'stages')
    seen=set(OLD['seeds']);out={x['output_sha256'] for x in OLD['samples']}
    src={tuple(x['input_sha256']) for x in OLD['samples']}
    for stage in STAGES:
        q=doc[stage];rows=q['data']['samples']
        need(q['data']['device_run'] is False and len(rows)==len(q['cases'])==len(q['data']['seeds'])==9,'members')
        need(q['data']['ownership']==OLD['ownership'],'ownership')
        for i,(point,witness,seed) in enumerate(zip(rows,q['cases'],q['data']['seeds'],strict=True)):
            need(type(seed) is str and 2**63<=int(seed)<2**64 and len(seed)<=20,'seed')
            seen.add(seed);out.add(point['output_sha256']);src.add(tuple(point['input_sha256']))
            need(point['words']==witness['words']==4177920 and point['errors']==0 and witness['out']==point['output_sha256'],'reference')
            need(point['rounds']==witness['rounds']==(32768 if i else 1),'count')
            need(witness['physical']==1044480 and witness['reordered']==2088960 and
                 sum(witness['quarters'])==2088960 and witness['quarters'][1::2]==[0,0],'occupancy')
    need(len(seen)==len(out)==len(src)==27,'overlap')
def build(folder,seeds):
    dataset,arrays=v.prepare(folder.resolve(strict=True),seeds)
    out=[]
    for (x,d),y,n in arrays:
        results=a.verify(x,d,y,n)
        results['profile']=digest((results.pop('masks')+results.pop('scales')).encode('ascii'))
        out.append(results)
    return dict(data=dataset,cases=out),arrays
def freeze(file,folder):
    if folder is None:
        doc=json.loads(file.read_bytes());verify(doc)
        return doc
    prior=json.loads(file.read_bytes()) if file.exists() else None
    doc={}
    for k in STAGES:
        seeds=v.plan(8) if prior is None else prior[k]['data']['seeds']
        doc[k]=build(folder,seeds)[0]
    verify(doc);raw=enc(doc)+b'\n'
    if prior is None:
        with file.open('xb') as f:f.write(raw)
    need(file.read_bytes()==raw,'immutable trial inputs')
    return doc
def main():
    need(len(sys.argv) in (1,2),'optional reference')
    f=HERE/'hold93.json'
    if len(sys.argv)>1:
        need((sys.argv[1]!='') and (Path(sys.argv[1])/'q36.py').is_file(),'reference folder')
    doc=freeze(f,Path(sys.argv[1]) if len(sys.argv)>1 else None)
    print('Two held-out input plans,',sum(x['words'] for q in doc.values() for x in q['cases']),'words',digest(f.read_bytes()))
if __name__=='__main__':main()
