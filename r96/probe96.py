"""Four distinct scale bytes, with each K32 contribution observable in isolation."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
from itertools import product
from math import comb
import json,sys,os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r95').is_dir() else HERE.parent/'release'
def need(c,why):
    if not c:raise ValueError(why)
def digest(b):return sha256(b).hexdigest()
def enc(x):return json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
def pin(f,h):
    need(f.is_file() and not f.is_symlink(),'path')
    z=f.read_bytes();need(digest(z)==h,'pinned '+f.name)
    return z
def anchor(name,h):
    p=ROOT/name
    for line in pin(p/'SHA256SUMS',h).decode().splitlines():
        filehash,f=line.split('  ')
        need(Path(f).name==f,'flat')
        pin(p/f,filehash)
R95='9be5cebc8bed2d985099ba180b843df4dcd1508ce54be2d5ce22b4db48964f09'
anchor('r95',R95)
sys.path.insert(0,str(ROOT/'r95'))
import numeric95 as ref
EXP=(-3,-2,1,3)
ONE=0x22222222
BWORDS=[0x22222222,0x11111111,0xaaaaaaaa,0x99999999]
VALUES=[1.,.5,-1.,-.5]
def proof():
    need(len({a+b for i,a in enumerate(EXP) for b in EXP[i:]})==10,'distinct pair sums')
    counts=Counter()
    for labels in product(range(4),repeat=8):
        wrong=sum(EXP[labels[i]]+EXP[labels[i+4]]!=2*EXP[i] for i in range(4))
        need(wrong==sum((labels[i],labels[i+4])!=(i,i) for i in range(4)),'coverage')
        counts[wrong]+=1
    need([counts[i] for i in range(5)]==[comb(4,i)*15**i for i in range(5)],'all effective assignments')
    return dict(cases=4**8,unseen=counts[0]-1,by_wrong_quarters=[counts[i] for i in range(5)],
         changed_words_per_quarter=510*128*16,exponents=list(EXP),
         aliases_per_operand=16,source_choices_with_mirrored_bytes=4096,wrong_single_operand=4080,
         fault_model='independent byte selections from the same four scales, constant over all panels',
         hardware_verified=False)
def construct():
    import numpy as np
    x=np.zeros((510,3,16,32,4),'<u4');d=np.empty((510,9),'<u4')
    x[:,0,:8,:,:]=ONE
    panel=np.arange(510,dtype='i4')[:,None]
    row=np.arange(8)[None,:]
    d[:,:8]=np.array(ref.a.MASK,dtype='<u4')[(row+panel)%6]*np.uint32(0x11111111)
    scale=np.array(EXP,dtype='i4')[(panel+np.arange(4))%4]
    d[:,8]=np.ascontiguousarray(scale+127,dtype='u1').view('<u4')[:,0]
    band=(panel+np.arange(64)[None,:]+np.arange(64)[None,:]//8)%4
    sign=(panel//4+np.arange(64)[None,:]//2)%4
    for j in range(4):
        elements=np.where(band==j,np.array(BWORDS,dtype='<u4')[sign],np.uint32(0))
        x[:,0,8:,:,j]=np.repeat(elements,4,axis=1).reshape(510,8,32)
    power=np.take_along_axis(scale,band,axis=1)
    rows=np.ldexp(32*np.array(VALUES,dtype='<f4')[sign],2*power)
    y=np.repeat(rows[:,None,:],128,axis=1)
    need(y.shape==(510,128,64) and y.dtype=='<f4' and np.isfinite(y).all() and np.all(y!=0),'exact table')
    return (x,d),y,1
def verify(buf):
    import numpy as np
    (x,d),y,n=buf
    need(n==1 and np.all(x[:,1:]==0) and np.all(x[:,0,:8]==ONE),'two steps, K128 only')
    need(x.shape==(510,3,16,32,4) and d.shape==(510,9) and y.shape==(510,128,64),'geometry')
    meta=d[:,:8]&15
    need(np.isin(meta,ref.a.MASK).all() and np.array_equal(0x11111111*meta,d[:,:8]),'pairs')
    a,b=ref.a.readplane(x,meta,0)
    lookup=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],dtype='f4')/2
    sv=np.column_stack([(d[:,8]>>(8*j))&255 for j in range(4)]).astype('i4')-127
    need(np.all(np.sort(sv,axis=1)==np.array(EXP)),'exponent set')
    qty=np.zeros_like(y)
    selected=np.zeros((510,64),'i4');width=[]
    for j in range(4):
        aa=lookup[a[:,:,32*j:32*j+32]];bb=lookup[b[:,:,32*j:32*j+32]]
        unscaled=aa@bb.transpose(0,2,1)
        term=np.ldexp(unscaled,2*sv[:,j,None,None])
        need(np.all(np.count_nonzero(aa,axis=2)==16),'one half')
        hit=np.count_nonzero(bb,axis=2)
        need(np.isin(hit,[0,32]).all() and np.all((hit>0).sum(axis=1)==16),'orthogonality')
        selected+=(hit>0)
        qty+=term+term
        width.append(int(np.count_nonzero(term)))
    need(width==[1044480]*4 and np.all(selected==1),'exposures')
    need(np.array_equal(qty.view('<u4'),y.view('<u4')),'direct K32 reference')
    return dict(samples=1,rounds=1,k128_steps=2,words=int(y.size),
        output=digest(y.tobytes()),panel=digest(x.tobytes()),descriptor=digest(d.tobytes()),
        words_per_quarter=width,scale_words=sorted(set(map(int,d[:,8]))),device=False)
def inspect():
    q=json.loads((HERE/'probe96.json').read_bytes())
    need(q['test']==proof() and q['case']['words']==4177920 and q['case']['device'] is False,'report')
    return q
def acquire():
    data=construct()
    need(verify(data)==inspect()['case'],'same probe')
    for v in (*data[0],data[1]):v.flags.writeable=False
    return data
def main():
    dest=HERE/'probe96.json'
    if sys.argv[1:]==['--verify']:
        print('Scale check',inspect()['test']['by_wrong_quarters']);return
    need(sys.argv[1:] in (['--build'],['--replay']),'mode')
    q=construct()
    spec=dict(case=verify(q),test=proof())
    raw=enc(spec)+b'\n'
    if sys.argv[1]=='--build':
        with dest.open('xb') as stream:stream.write(raw)
    need(raw==dest.read_bytes(),'manifest')
    for k in range(4):
        (x,d),y,n=construct()
        byte=(d[:,8]>>(8*k))&255
        wrong=((d[:,8]>>(8*((k+1)%4)))&255)
        d[:,8]^=(byte^wrong)<<(8*k)
        try:verify(((x,d),y,n))
        except ValueError:continue
        raise AssertionError('wrong broadcast')
    print('Nonuniform scales',digest(raw),spec['case']['words_per_quarter'],spec['test']['by_wrong_quarters'])
if __name__=='__main__':main()
