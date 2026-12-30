"""Restore uncompressed E2M1 by physical coordinate. No GPU calls."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import os,sys,json
for k in ['MKL_NUM_THREADS','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS']:os.environ[k]='1'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r60').is_dir() else HERE.parent/'release'
INPUT='c74aa7d78d158cd4c48605ad9b024a03fc56ff66e0f0e5417b2f321b735d0739'
R60='aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708'
MASK=[4,8,12,9,13,14]
def need(q,msg):
    if not q:raise ValueError(msg)
def sha(a):return sha256(a).hexdigest()
def pin(f,h):
    need(f.is_file() and not f.is_symlink() and sha(f.read_bytes())==h,'pin '+f.name)
    return f.read_bytes()
def enc(q):return json.dumps(q,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def sources():
    b=pin(ROOT/'r60/SHA256SUMS',R60)
    for line in b.decode('ascii').splitlines():
        h,k=line.split('  ');need(k==Path(k).name,'file name')
        pin(ROOT/'r60'/k,h)
    return json.loads(pin(HERE/'inputs86.json',INPUT))
def readplane(x,meta,plane):
    import numpy as np
    need(type(plane) is int and 0<=plane<3,'plane')
    w=8 if plane==0 else 4
    if plane:need(not np.any(x[:,plane]&0xc3c3c3c3),'K64 padding')
    def load(row,k,left):
        lane=4*(row%8)+(k//w)%4
        block=row//16 if left else 8+row//8
        reg=2*(k//(w*4))+(row//8)%2 if left else k//(w*4)
        shift=(32//w)*(k%w)+(2 if plane else 0)
        return ((x[:,plane,block,lane,reg]>>shift)&15).astype('u1')
    row,k=np.ogrid[:128,:8*w]
    packed=load(row,k,True)
    need(np.all(packed&7),'stored A zero')
    b=load(*np.ogrid[:64,:16*w],False)
    a=np.zeros((len(x),128,16*w),dtype='u1')
    pair_size=w//4
    sel=(meta[:,row//16]>>(2*((k//pair_size)%2)))&3
    col=(k//(2*pair_size))*4*pair_size+sel*pair_size+k%pair_size
    need(np.all(col[:,:,1:]>col[:,:,:-1]),'packed order')
    np.put_along_axis(a,col,packed,axis=2)
    return a,b
def verify(x,desc,expected,n):
    import numpy as np
    size=len(x)
    need(x.shape==(size,3,16,32,4) and x.dtype=='<u4' and desc.shape==(size,9) and desc.dtype=='<u4','layout')
    need(n in [1,32768] and expected.shape==(size,128,64) and expected.dtype=='<f4','oracle')
    meta=desc[:,:8]&15
    need(np.isin(meta,MASK).all() and np.array_equal(0x11111111*meta,desc[:,:8]),'ordered metadata')
    need(np.isin(desc[:,8],[0x7e7e7e7e,0x7f7f7f7f]).all(),'scale')
    a,b=readplane(x,meta,0)
    nonzero=(a&7)!=0
    units=nonzero.reshape(-1,4,2)
    need((units[:,:,0]==units[:,:,1]).all() and (units.sum(axis=(1,2))==4).all(),'physical groups')
    small=nonzero.reshape(-1,4).sum(axis=1).astype('i4')
    hist=np.bincount(small,minlength=5).tolist()
    c=np.column_stack([np.arange(0,128,2),np.arange(1,128,2)]).reshape(16,4,2).transpose(0,2,1).ravel()
    need(np.array_equal(np.sort(c),np.arange(128)),'permutation')
    scale=np.where(desc[:,8]==0x7f7f7f7f,n/2,n/8).astype('f4')[:,None,None]
    lut=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],dtype='f4')
    need(float(abs(lut[a]).max())*float(abs(lut[b]).max())*64*(2*n)<2**24,'accumulation')
    dot=lut[a] @ lut[b].transpose(0,2,1)
    total=np.zeros_like(dot)
    for j in range(2):
        y,z=readplane(x,meta,j+1)
        need(np.all(((y&7)!=0).reshape(-1,4).sum(axis=1)==2),'K64 group')
        positions=c[64*j:64*(j+1)]
        need(np.array_equal(y,a[:,:,positions]) and np.array_equal(z,b[:,:,positions]),'K64 coordinates')
        total+=lut[y] @ lut[z].transpose(0,2,1)
    # The reference stores positive zeros after exact integer accumulation.
    need(np.array_equal(dot,total) and np.array_equal((dot*scale).view('<u4'),expected.view('<u4')),'words')
    log=''.join(str(MASK.index(int(x))) for x in meta.ravel())
    return dict(masks=log,scales=''.join('1' if s==0x7f7f7f7f else '0' for s in desc[:,8]),
       physical=units.shape[0],quarters=hist,reordered=2*units.shape[0],words=expected.size,
       a=sha(a.tobytes()),b=sha(b.tobytes()),out=sha(expected.tobytes()),rounds=n)
def write(p,data):
    if not p.exists():
        with p.open('xb') as f:f.write(data)
    need(p.is_file() and not p.is_symlink() and p.read_bytes()==data,'changed '+p.name)
def prepare(folder):
    facts=sources()
    sys.path.insert(0,str(ROOT/'r60'))
    import verify510 as v
    proof,groups=v.prepare(folder.resolve(strict=True),facts['seeds'])
    need(enc(proof)==enc(facts),'frozen inputs')
    return groups
def audit(folder,cache=None):
    groups=prepare(folder)
    out=[]
    for i,((x,d),y,n) in enumerate(groups):
        q=verify(x,d,y,n)
        if cache is not None:
            cache.mkdir(exist_ok=True)
            need(cache.is_dir() and not cache.is_symlink(),'cache')
            write(cache/('case%02d.bin'%i),x.tobytes()+d.tobytes())
        print('checked',i,q['physical'],q['quarters'],flush=True)
        out.append(q)
    return dict(inputs=INPUT,cases=out,device=False,physical=sum(q['physical'] for q in out),
        reordered=sum(q['reordered'] for q in out),words=sum(q['words'] for q in out),
        quarter_exceptions=sum(q['quarters'][0]+q['quarters'][4] for q in out))
def verify_manifest():
    import struct
    info=sources()
    data=json.loads((HERE/'layout86.json').read_bytes())
    need(data['device'] is False and data['inputs']==INPUT and len(data['cases'])==9,'record')
    bad=0
    for i,(q,s) in enumerate(zip(data['cases'],info['samples'],strict=True)):
        m=q['masks'];scale=q['scales']
        need(len(m)==4080 and set(m)==set('012345') and len(scale)==510 and set(scale)<=set('01'),'scope')
        raw=b''.join(struct.pack('<9I',*[MASK[int(c)]*0x11111111 for c in m[8*k:8*k+8]],(126+int(v))*0x01010101)
               for k,v in enumerate(scale))
        need(sha(raw)==s['input_sha256'][1],'descriptor hash')
        h=(m.count('0')+m.count('5'))*256
        need(q['quarters']==[h,0,2088960-2*h,0,h] and q['physical']==1044480 and q['reordered']==2088960,'groups')
        need(q['words']==s['words']==4177920 and q['out']==s['output_sha256'] and
            q['rounds']==s['rounds']==(32768 if i else 1),'oracle binding')
        bad+=2*h
    need(data['quarter_exceptions']==bad and data['words']==37601280 and data['physical']==9400320
        and data['reordered']==18800640,'totals')
    return data
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolation')
    if sys.argv[1:]!=['--verify']:
        need(len(sys.argv) in [3,4] and sys.argv[1] in ['--record','--regenerate'],'arguments')
        results=audit(Path(sys.argv[2]),Path(sys.argv[3]) if len(sys.argv)==4 else None)
        path=HERE/'layout86.json'
        if sys.argv[1]=='--record':write(path,enc(results)+b'\n')
        need(path.read_bytes()==enc(results)+b'\n','records')
    doc=verify_manifest()
    print({k:v for k,v in doc.items() if k not in ('cases','inputs')})
