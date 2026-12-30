"""Numerical identity of three representations on nine unchanging sparse inputs."""
from pathlib import Path
import os,json,sys
for k in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scale89 import sha,pin,need,enc,HERE,ROOT,t
R86='db9e8f612469d50590c413b0f6f9cd87aff5e71ad55c6138fd146225eea7f3e0'
INPUT='db362058d7ea332c8395789b8f0c533a2257279e165acdddf347df16d71b0fcc'
t.sealed('r86',R86)
sys.path.insert(0,str(ROOT/'r86'))
import layout86
def inputs():
    spec=json.loads(pin(HERE/'inputs89.json',INPUT))
    old=json.loads((ROOT/'r86/inputs86.json').read_bytes())
    need(len(spec['samples'])==9 and spec['device_run'] is False,'inputs')
    need(set(old['seeds']).isdisjoint(spec['seeds']) and len(set(spec['seeds']))==9,'fresh')
    need(len(set(v['output_sha256'] for v in spec['samples']+old['samples']))==18,'fresh outputs')
    return spec
def h(x):return sha(memoryview(x).cast('B'))
def equivalent(byte,kind):
    if kind=='ue4m3':
        need(byte in (0x30,0x38),'unsigned E4M3 exponent')
        return 2**((byte>>3)-7)*(8+(byte&7))/8
    need(kind=='ue8m0' and byte in (0x7e,0x7f),'E8M0 exponent')
    return 2**(byte-127)
def new_meta(d):
    import numpy as np
    need(d.shape==(510,9) and d.dtype=='<u4' and np.isin(d[:,8],[0x7e7e7e7e,0x7f7f7f7f]).all(),'input scale')
    result=d.copy()
    result[:,8]=np.where(d[:,8]==0x7e7e7e7e,0x30303030,0x38383838)
    result.flags.writeable=False
    return result
def check_scales(left,right):
    import numpy as np
    need(left.shape==right.shape==(510,9) and left.dtype==right.dtype=='<u4','scale inputs')
    need(np.array_equal(left[:,:8],right[:,:8]),'mask change')
    for a,b in zip(left[:,8],right[:,8],strict=True):
        old=[equivalent(x,'ue8m0') for x in int(a).to_bytes(4,'little')]
        new=[equivalent(x,'ue4m3') for x in int(b).to_bytes(4,'little')]
        need(old==new and old[2:]==old[:2] and old[0]==old[1],'different values')
def data(meta):
    import numpy as np
    y=meta[:,8].copy().view('u1').reshape(510,4)
    return np.bincount(y[:,0],minlength=256).tolist()
def audit(arrays,cache=None):
    import numpy as np
    q=inputs();results=[]
    lut=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],dtype='f4')
    for i,(((x,d),target,n),ref) in enumerate(zip(arrays,q['samples'],strict=True)):
        need([h(x),h(d)]==ref['input_sha256'] and h(target)==ref['output_sha256'] and n==ref['rounds'],'CPU reference')
        verify=layout86.verify(x,d,target,n)
        nd=new_meta(d)
        check_scales(d,nd)
        a,b=layout86.readplane(x,d[:,:8]&15,0)
        parts=[]
        for start in range(0,128,32):
            sl=slice(start,start+32)
            parts.append(lut[a[:,:,sl]]@lut[b[:,:,sl]].transpose(0,2,1))
        # Compute the full-width, two-scale and four-scale versions separately.
        for width,m,kind in [(2,d,'ue8m0'),(4,d,'ue8m0'),(4,nd,'ue4m3')]:
            buffer=np.zeros_like(parts[0])
            for j in range(width):
                scales=np.array([equivalent((int(v)>>(8*j))&255,kind) for v in m[:,8]],dtype='f4')
                section=parts[j] if width==4 else parts[2*j]+parts[2*j+1]
                buffer+=section*(scales**2)[:,None,None]
            result=buffer*np.float32(n/2)
            need(np.array_equal(result.view('<u4'),target.view('<u4')),'scale reconstruction')
        histogram=data(nd)
        need(histogram[0x30]+histogram[0x38]==510,'scale counts')
        result=dict(index=i,rounds=n,words=int(target.size),out=h(target),partial=[h(v) for v in parts],
            counts=[histogram[k] for k in (0x30,0x38)],panel=h(x),meta=h(d),converted=h(nd),
            grouped=verify['physical'],masks=sha(verify['masks'].encode('ascii')))
        results.append(result)
        if cache is not None:
            cache.mkdir(exist_ok=True)
            need(cache.is_dir() and not cache.is_symlink(),'path')
            layout86.write(cache/('wire%02d.bin'%i),x.tobytes()+d.tobytes()+nd.tobytes())
        print('logical matrices',i,result['counts'],flush=True)
    return dict(cases=results,inputs=INPUT,layouts=R86,measured=False,words=9*4177920,
         reconstructions=27,formats=['ue8m0_4','ue8m0_2','ue4m3_4'])
def load_arrays(path):
    inputs()
    import fresh89
    return fresh89.freeze(path)
def test():
    import numpy as np
    d=np.full((510,9),0x7f7f7f7f,'<u4')
    d[::2,8]=0x7e7e7e7e
    x=new_meta(d)
    check_scales(d,x)
    count=0
    for i in [0,1,508,509]:
        for k in range(9):
            for bit in range(32):
                y=x.copy();y[i,k]^=1<<bit
                try:check_scales(d,y)
                except ValueError:count+=1
                else:raise AssertionError((i,k,bit))
    need(count==1152,'mutations')
    print('Rejected scale and mask changes',count)
def main():
    if sys.argv[1:]==['--test']:return test()
    need(len(sys.argv) in [3,4] and sys.argv[1] in ('--create','--compare'),'command')
    arrays=load_arrays(Path(sys.argv[2]))
    cache=Path(sys.argv[3]) if len(sys.argv)==4 else None
    v=audit(arrays,cache)
    raw=enc(v)+b'\n'
    out=HERE/'formats89.json'
    if sys.argv[1]=='--create':
        with out.open('xb') as h:h.write(raw)
    need(raw==out.read_bytes(),'different outputs')
    print('Numeric equivalence',sha(raw),v['words'])
if __name__=='__main__':main()
