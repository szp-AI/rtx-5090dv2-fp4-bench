"""CPU-only address labels, K128 and both K64 planes. Never launches a kernel."""
from pathlib import Path
from hashlib import sha256
import json
import subprocess
import sys


def need(v,why):
    if not v:
        raise ValueError(why)


def attach(root):
    def checked(f,digest):
        raw=f.read_bytes()
        need(not f.is_symlink() and sha256(raw).hexdigest()==digest,f.name)
        return raw
    base=root/'r60'
    index=checked(base/'SHA256SUMS','aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708')
    for line in index.decode().splitlines():
        h,name=line.split('  ')
        need(name==Path(name).name,'path')
        checked(base/name,h)
    host=checked(root/'r61/host.json','acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96')
    checked(root/'r82/tile82.py','d1f0f714100e7b1c1d9203544eb264d82234f9a2a896c63edda5d17855438d89')
    sys.path.insert(0,str(base))
    import check_arms
    bits,q=check_arms.attach(root/'r36/s2')
    return bits,q,json.loads(host)['inputs']


def factors(q):
    # Work in half-units on each side. The two identical K128 steps give dot/2.
    import numpy as np
    rows=np.arange(128)
    cols=np.arange(64)
    a=np.ones((128,64),'u1')
    b=np.zeros((64,64),'u1')
    products=sorted(((q.A[i]*q.A[j],i,j) for i in range(1,8) for j in range(1,8)),reverse=True)
    slot=0

    def add(weight,left,right):
        nonlocal slot
        while weight:
            v,i,j=next(z for z in products if z[0]<=weight)
            a[:,slot]=left(i)
            b[:,slot]=right(j)
            weight-=v
            slot+=1

    # Signed row bits give 64*r - 4064. Signed top column bit gives c - 32.
    for k in range(7):
        add(32<<k,lambda i:np.where(rows&(1<<k),i,i+8),lambda j:j)
    for k in range(5):
        add(1<<k,lambda i:i,lambda j:np.where(cols&(1<<k),j,0))
    add(32,lambda i:i,lambda j:np.where(cols<32,j+8,0))
    add(1,lambda i:np.where(rows<64,1,2),lambda j:j)
    add(1,lambda i:i,lambda j:j+8)
    need(slot<=64 and (q.VAL[a]!=0).all(),'sparse slots')
    return a,b,slot


def fixture(q,second):
    import numpy as np
    a,b,slots=factors(q)
    p=np.zeros((510,3,16,32,4),'<u4')
    d=np.empty((510,9),'<u4')
    y=np.empty((510,128,64),'<f4')
    for start in range(0,510,30):
        sl=slice(start,start+30)
        t=np.arange(start,start+30)
        mask=4096+2*t if second else t
        pair=q.PAIRS[t%6]
        d[sl,:8]=((pair[:,0]+4*pair[:,1]).astype('<u4')*0x11111111)[:,None]
        d[sl,8]=0x7f7f7f7f
        ac=a[np.arange(128)^(mask[:,None]>>6)]
        selected=b[np.arange(64)^(mask[:,None]&63)]
        k=np.arange(64)
        loc=8*(k//4)+2*pair[:,(k//2)%2]+k%2
        bc=np.zeros((30,64,128),'u1')
        np.put_along_axis(bc,loc[:,None,:],selected,axis=2)
        p[sl,0]=q.ref.encode(ac,bc,4)
        aq=ac.reshape(30,128,16,2,2).swapaxes(3,4).reshape(30,128,64)
        dot=np.zeros((30,128,64),'i4')
        for h in range(2):
            ix=q.REORDER[h*64:h*64+64]
            plane=q.ref.encode(aq[:,:,h*32:h*32+32],bc[:,:,ix],8)
            p[sl,1+h]=plane
            left,right=q.decode64(plane,d[sl,:8])
            need(np.all(np.count_nonzero(left.reshape(-1,4),axis=1)==2),'2:4')
            dot+=left@right.swapaxes(1,2)
        addr=np.arange(8192)[None,:]^mask[:,None]
        expected=addr-4096+(addr>=4096)
        need(np.array_equal(dot.reshape(30,8192),expected),'K64 dot')
        y[sl]=dot*0.5
    return (p,d),y,slots


def paired_counts(left):
    """Fixture-specific support: each selected pair has two nonzero values."""
    import numpy as np
    nz=left.reshape(-1,4,2)!=0
    need(np.array_equal(nz[:,:,0],nz[:,:,1]),'K128 split pair')
    need((nz[:,:,0].sum(axis=1)==2).all(),'K128 pair count')
    return np.bincount(nz.reshape(-1,4).sum(axis=1),minlength=5)


def support(q,x):
    """Cross-check actual K128 and both K64 panels; no digest substitutions."""
    import numpy as np
    p,d=x
    hist=np.zeros(5,'i8')
    for start in range(0,510,30):
        sl=slice(start,start+30)
        full,_=q.ref.decode(p[sl,0],d[sl,:8],4)
        hist+=paired_counts(full)
        for h in (0,1):
            left,_=q.decode64(p[sl,1+h],d[sl,:8])
            need(np.array_equal(left,full[:,:,q.REORDER[64*h:64*h+64]]),'K reorder')
            need((np.count_nonzero(left.reshape(-1,4),axis=1)==2).all(),'K64 group')
    replay=subprocess.check_output(['node',Path(__file__).with_suffix('.cjs'),'--support'],
                                   input=p.tobytes()+d.tobytes(),timeout=60)
    need(json.loads(replay)==hist.tolist(),'support disagreement')
    return hist.tolist()


def collisions(ys,w):
    # Each prefix counts equal bits for the same pair on every input in it.
    import numpy as np
    left,right=np.triu_indices(8,1)
    result=[]
    for i,y in enumerate(ys):
        a=y.view('<u4').reshape(510,8//w,w,2,8,w,8//w,4,2)
        a=a.transpose(0,1,5,2,6,4,7,3,8).reshape(4080,8,32,4)
        same=a[:,left]==a[:,right]
        if i==0:
            keep=same
        else:
            keep &= same
        vec=keep.all(axis=3)
        result.append([int(keep.sum()),int(vec.sum()),int(vec.all(axis=2).sum())])
    return result


def main(root):
    bits,q,host=attach(root)
    import numpy as np
    hist=[]
    baselines=[]
    for i,seed in enumerate(host['seeds'][:3]):
        n=1 if not i else 32768
        x,y=q.probe(int(seed)) if not i else q.ref.witness(int(seed),n)
        q.case(x,y,n)
        need(bits.check((x,y,n))==host['samples'][i],'reference')
        hist.append(support(q,x))
        baselines.append(y)
    labels=[]
    manifests=[]
    for second in (False,True):
        x,y,slots=fixture(q,second)
        _,info=q.case(x,y,1)
        rec=bits.check((x,y,1))
        need(rec['input_sha256']==info['inputs'] and rec['output_sha256']==info['outputs'][0][1],'digest')
        need(not (y==0).any() and not (y.view('<u4')==0x96969696).any(),'sentinels')
        counts=support(q,x)
        need(counts==[348160,0,1392640,0,348160],'address fixture mask mix')
        hist.append(counts)
        manifests.append(rec)
        labels.append(y)
    need((labels[0]!=labels[1]).all(),'previous input')
    # Sort ordered pairs without a probabilistic hash.
    codes=[(2*v).astype('i4')+4096-(v>0) for v in labels]
    need(np.unique((codes[0]<<13)|codes[1]).size==4177920,'alias')
    need(labels[0][0,0,0]==labels[0][1,0,1] and labels[1][0,0,0]!=labels[1][1,0,1],'joint control')
    report=[collisions(ys,w) for ys in [baselines,labels] for w in [2,4]]
    need(report[2:]==[[[0,0,0],[0,0,0]]]*2,'within warp')
    command=['node',Path(__file__).with_suffix('.cjs')]
    buf=b''.join(y.tobytes() for y in baselines+labels)
    replay=json.loads(subprocess.check_output(command,input=buf,timeout=90))
    need(replay==report,'independent inversion or counts')
    print(json.dumps(dict(device_run=False,k128_quartets=hist,active_slots=slots,labels=manifests,prefix_counts=report),indent=2))


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
