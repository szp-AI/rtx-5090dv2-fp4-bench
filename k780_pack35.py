"""Pack relative timestamps losslessly after the GPU run. No CUDA calls."""
from pathlib import Path
import sys,json,hashlib,gzip,lzma,shutil
import numpy as np
def encode(a):
    ids,t,c=a
    assert np.all(ids==ids[0:1,:,:1]) and ids.max()<65536
    parts=[ids[0,:,0].astype('<u2').tobytes()]
    for r in [t,c]:
        seq=np.diff(r,axis=0,prepend=np.zeros_like(r[:1])).astype('<u4')
        parts.append(seq.reshape(-1).view('u1').reshape(-1,4).T.tobytes())
    return b''.join(parts)
def decode(payload,shape):
    _,n,b,w=shape
    raw=np.frombuffer(payload,'u1')
    ids=np.broadcast_to(raw[:b*2].view('<u2')[None,:,None],(n,b,w))
    x=raw[b*2:].reshape(2,4,-1).transpose(0,2,1).copy().view('<u4').reshape(2,n,b,w)
    return np.concatenate([ids[None].astype('<u4'),x.cumsum(axis=1,dtype='<u4')])
def pack(source,target):
    target.mkdir(exist_ok=False)
    for name in ['manifest','power','pilot','q','checks']:
        f=source/(name+'.json.gz')
        if f.exists():shutil.copyfile(f,target/f.name)
    for j in range(16):
        f=source/('panel'+str(j)+'.json.gz')
        meta=json.loads(gzip.decompress(f.read_bytes()))
        shutil.copyfile(f,target/f.name)
        body=bytearray()
        for row in meta:
            if 'shape' not in row:continue
            a=(source/(str(j)+'_'+row['name']+'.bin')).read_bytes()
            assert hashlib.sha256(a).hexdigest()==row['sha256']
            p=encode(np.frombuffer(a,'<u4').reshape(row['shape']))
            assert decode(p,row['shape']).tobytes()==a
            body+=len(p).to_bytes(4,'little')+p
        packed=lzma.compress(body,preset=2)
        assert lzma.decompress(packed)==body
        (target/f'panel{j}.xz').write_bytes(packed)
        print(j,len(packed),flush=True)
if __name__=='__main__':pack(Path(sys.argv[1]),Path(sys.argv[2]))
