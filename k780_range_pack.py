"""Prepare pinned synthetic data and CUBIN inputs on the CPU. No CUDA calls."""
import argparse,ctypes as C,gzip,hashlib,json,os
from pathlib import Path
import k780_bridge as br

def payload(src,dll,with_marker=False):
    d=br.d
    ref=json.load(gzip.open(Path(__file__).with_name('k780_bridgeA.json.gz')))
    obj,expected=br.prepare(src,dll)
    if expected!=ref['trace']:raise ValueError('unexpected reference')
    files={}
    keys=('upstream','int8','fp4','h16','h32','scalar')
    for key in keys + (('watch16',) if with_marker else ()):
        b=obj[key][0]
        if hashlib.sha256(b).hexdigest()!=ref['profiles'][key]['module_input_sha256']:
            raise ValueError('new binary '+key)
        files[key+'.cubin']=b
    # Capture the host-generated arrays without creating a CUDA context.
    parts={}
    def upload(device,stack,count,data=None):
        i=len(parts)+1
        parts[i]=data.tobytes() if data is not None else bytes(count)
        if len(parts[i])!=count:raise ValueError('input size')
        return C.c_uint64(i)
    old=d.memory
    d.memory=upload
    try:q=d.Data(None,None,1360,65536,81131,'greedy')
    finally:d.memory=old
    for key in ('a','b','pairs'):
        files[key+'.bin']=parts[getattr(q.p,key)]
    return files

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('directory',type=Path)
    p.add_argument('--with-marker',action='store_true',help='include watch16 for PM sampling')
    a=p.parse_args()
    files=payload(a.source,a.nvrtc.resolve(strict=True),a.with_marker)
    a.directory.mkdir(exist_ok=False)
    for name,b in files.items():
        (a.directory/name).write_bytes(b)
        print(name,len(b),hashlib.sha256(b).hexdigest())
