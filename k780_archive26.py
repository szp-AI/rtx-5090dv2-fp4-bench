"""Lossless repacking of the two R26 warp-level logs. No GPU use."""
from pathlib import Path
import base64,gzip,hashlib,json,lzma,sys
import numpy as np


def unpack(path):
    with lzma.open(path,'rb') as f:
        doc=json.loads(f.readline(2**20))
        nr=len(doc['rows'])
        if nr not in (576,1152,1296):raise ValueError('row count')
        size=nr*170*8*4*4
        raw=f.read(size+1)
        if len(raw)!=size:raise ValueError('array length')
    # Keep low bytes together. Each frame contains 170 SMs by 8 warp indices.
    delta=np.frombuffer(raw,'u1').reshape(4,4,nr,170*8).transpose(2,1,3,0).copy().view('<u4').reshape(nr,4,-1)
    ticks=np.cumsum(delta,axis=2,dtype='<u4')
    stamps=(ticks.transpose(0,2,1).copy()*np.uint32(32)).astype('<u4')
    for row,times in zip(doc['rows'],stamps):
        row['stamps']=base64.b64encode(times.tobytes()).decode('ascii')
    return doc


def pack(path):
    with gzip.open(path,'rb') as f:doc=json.load(f)
    q=np.stack([np.frombuffer(base64.b64decode(x.pop('stamps'),validate=True),'<u4') for x in doc['rows']])
    if np.any(q%32):raise ValueError('cannot pack a non-32 ns sample')
    ticks=(q//32).reshape(len(q),170*8,4).transpose(0,2,1).copy()
    ticks[:,:,1:]-=ticks[:,:,:-1].copy()
    payload=ticks.astype('<u4').view('u1').reshape(len(q),4,-1,4).transpose(3,1,0,2).tobytes()
    out=path.with_suffix('.xz')
    with lzma.open(out,'xb',preset=5) as f:
        f.write(json.dumps(doc,separators=(',',':')).encode('ascii')+b'\n')
        f.write(payload)
    with gzip.open(path,'rb') as f:
        if unpack(out)!=json.load(f):raise ValueError('lossy pack')
    print(out,out.stat().st_size,hashlib.sha256(out.read_bytes()).hexdigest())


if __name__=='__main__':
    for name in sys.argv[1:]:pack(Path(name))
