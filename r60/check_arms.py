"""Offline, full CPU comparisons for the 2 x 2 candidate layouts."""
from pathlib import Path
from hashlib import sha256
import sys,json,secrets
base=Path(__file__).resolve().parent
def need(v,t):
    if not v:raise ValueError(t)
def attach(folder):
    for f,h in [('q36.py','af748fd4aa089d21dee638244da8837be6bf91ae4ac09e6ee4cf8f9f49e73978'),
        ('reference36.py','025f7ae0bf4731f20b3be6854accb7b57f27d765cb06418ecb8ca79951fc99aa'),
        ('wire36.py','3e4d7b0ad936070fe5c697ab0f47aaeb1e165197b48ef935a3c9f64369701467')]:
        need(sha256((folder/f).read_bytes()).hexdigest()==h,'R36 reference '+f)
    sys.path[:0]=[str(base),str(folder)]
    import bits,q36
    return bits,q36
def dataset(q,seeds,rounds):
    import numpy as np
    need(len(seeds)==4 and len(set(seeds))==4 and rounds in (1,8192),'seed batch')
    trials=[q.probe(s) if rounds==1 else q.ref.witness(s,32768) for s in seeds]
    x=tuple(np.concatenate([v[0][k] for v in trials]) for k in range(2))
    y=np.concatenate([v[1] for v in trials])
    if rounds!=1:y*=np.float32(.25)
    need(y.shape==(2040,128,64) and not np.any(y.view('<u4')==0x96969696),'poison')
    for v in [*x,y]:v.flags.writeable=False
    return x,y,rounds
def review(folder,seeds):
    bits,q=attach(folder)
    need(len(seeds)==12 and len(set(seeds))==12,'seed count')
    out=dict(device_run=False,seeds=list(map(str,seeds)),runs=[],
        ownership=[bits.places(w,k) for w,k in [(4,'0132'),(8,'0321'),(16,'0321')]])
    for i,n in enumerate([1,8192,8192]):
        out['runs'].append(bits.check(dataset(q,seeds[4*i:4*i+4],n)))
    return out
def main():
    host=Path(sys.argv[1]).resolve();file=Path(sys.argv[2])
    if file.exists():
        prev=json.loads(file.read_bytes())
        data=review(host,[int(x) for x in prev['seeds']])
        need(data==prev,'transcript')
    else:
        data=review(host,[secrets.randbits(63)+(1<<63) for _ in range(12)])
        with file.open('xb') as f:f.write((json.dumps(data,indent=2,sort_keys=True)+'\n').encode())
    print('Verified',sum(z['words'] for z in data['runs']),'words from 12 seeds, no GPU calls')
if __name__=='__main__':main()
