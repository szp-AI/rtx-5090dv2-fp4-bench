"""Verify all four fragment layouts against new synthetic sparse FP4 inputs."""
from pathlib import Path
from hashlib import sha256
import sys,json,os
for var in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[var]='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from layout95 import ARMS,piece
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

def mapped(x,d,y,n):
    import numpy as np
    av,bv=a.readplane(x,d[:,:8]&15,0)
    lookup=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],dtype='f4')
    left=lookup[av].reshape(170,3,8,16,128)
    right=lookup[bv].reshape(170,3,8,8,128)
    coeff=np.where(d[:,8].reshape(170,3)==0x7f7f7f7f,n/2,n/8).astype('f4')
    expected=y.view('<u4').reshape(170,-1)
    outputs={}
    for name in ARMS:
        buf=np.full_like(expected,0x96969696)
        words=0
        for w in range(8):
            for panel,r,c in piece(name,w):
                dot=left[:,panel,r]@right[:,panel,c].transpose(0,2,1)
                dots=(dot*coeff[:,panel,None,None]).view('<u4')
                fragments=dots.reshape(170,2,8,4,2).transpose(0,2,3,1,4).reshape(170,32,4)
                lane=np.arange(32)[:,None];h=np.arange(4)[None,:]
                offset=8192*panel+(16*r+lane//4+(h//2)*8)*64+8*c+(lane%4)*2+h%2
                need(np.all(buf[:,offset]==0x96969696),'write overlap')
                buf[:,offset]=fragments
                words+=fragments.size
        need(np.array_equal(buf,expected) and words==4177920,'mapped output')
        outputs[name]=digest(buf.tobytes())
    return outputs
def inspect(q):
    rows=q['data']['samples'];d=q['data']
    need(len(rows)==len(d['seeds'])==len(q['cases'])==9 and not d['device_run'],'count')
    need(len(set(d['seeds']+OLD['seeds']))==18 and d['ownership']==OLD['ownership'],'fresh inputs')
    need(len(set(tuple(r['input_sha256']) for r in rows+OLD['samples']))==18,'different inputs')
    need(len(set(r['output_sha256'] for r in rows+OLD['samples']))==18,'different outputs')
    for j,(s,r) in enumerate(zip(rows,q['cases'])):
        need(s['rounds']==r['rounds']==(1 if j==0 else 32768) and s['words']==r['words']==4177920 and s['errors']==0,'oracle')
        need(s['output_sha256']==r['out'] and r['mapped']==dict.fromkeys(ARMS,r['out']),'new partitions')
        need(sum(r['quarters'])==2088960 and r['quarters'][1::2]==[0,0] and r['physical']==1044480,'paired')
def build(folder,seeds,recheck=True):
    data,arrays=v.prepare(folder.resolve(strict=True),seeds);out=[]
    if not recheck:return data,arrays
    for (x,d),y,n in arrays:
        r=a.verify(x,d,y,n)
        r['profile']=digest((r.pop('masks')+r.pop('scales')).encode('ascii'))
        r['mapped']=mapped(x,d,y,n)
        out.append(r)
    result=dict(data=data,cases=out)
    inspect(result)
    return result,arrays
def main():
    dest=HERE/'inputs95.json'
    need(len(sys.argv)<=3,'[REFERENCE [NEW_DIRECTORY]]')
    old=json.loads(dest.read_bytes()) if dest.exists() else None
    if len(sys.argv)>1:
        status,arrays=build(Path(sys.argv[1]),old['data']['seeds'] if old else v.plan(8))
        raw=enc(status)+b'\n'
        if not old:
            with dest.open('xb') as f:f.write(raw)
        need(dest.read_bytes()==raw,'replay')
        if len(sys.argv)==3:
            d=Path(sys.argv[2]);d.mkdir(exist_ok=False)
            for j,((x,m),_,_) in enumerate(arrays):
                with (d/('test'+str(j)+'.bin')).open('xb') as f:
                    f.write(x.tobytes());f.write(m.tobytes())
    inspect(json.loads(dest.read_bytes()))
    print('CPU manifest',digest(dest.read_bytes()),9*4177920,4*9*4177920)
if __name__=='__main__':main()
