"""Encode a row, a column, and a metadata source simultaneously in every FP32 output."""
from pathlib import Path
import sys,os,hashlib,json,itertools
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r86').is_dir() else HERE.parent/'release'
sys.path.insert(0,str(ROOT/'r86'))
from layout86 import readplane,need,sha,enc,MASK
WORDS=510*128*64
LUT=(0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12)
DELTA=(-3,-2,1,-1,2,3)
COORDS=list(itertools.product(range(4),range(7)))
A=((1,-1,1,-1),(3,2,1,1),(8,3,2,1),(12,6,2,1),(12,8,6,2))
UA=[tuple((-1 if v<4 else 1)*z for z in A[abs(v-4)])+(1,1,2,3)*2+(1,1,1,1) for v in range(8)]
UB=[(6,)*8+(min(4,u),)*8+(max(0,u-4),)*8+(-1,-1,-1,0,0,0,1,2) for u in range(6)]
def symbol(x,i,radix):
    if i<6:return (x//(radix**i))%radix
    return -sum((x//radix**j)%radix for j in range(6))%radix
def dot(a,b,m):return 42*(a-4)+7*b+DELTA[m]
def proof():
    values=[];bound=0
    for a,b,m in itertools.product(range(8),range(6),range(6)):
        low=MASK[m]&3;high=MASK[m]>>2
        terms=[v*UB[b][8*(j//4)+2*(low if j%4<2 else high)+j%2] for j,v in enumerate(UA[a])]
        y=sum(terms);bound=max(bound,sum(map(abs,terms)))
        need(y==dot(a,b,m) and y!=0,'encoding')
        values.append(y)
    need(len(set(values))==288 and bound*65536<2**24,'separation and exact accumulation')
    # With one missing coordinate the checksum recovers that symbol.
    # Verify this using all actual row, column and metadata addresses.
    codes=[]
    for count,radix in [(65280,8),(32640,6),(4080,6)]:
        book=[bytes(symbol(x,j,radix) for j in range(7)) for x in range(count)]
        need(all(sum(v)%radix==0 for v in book),'parity')
        for t in range(7):need(len({s[:t]+s[t+1:] for s in book})==count,'one missing')
        codes.append([count,radix,sha(b''.join(book))])
    total=65280*32640*4080
    return dict(codes=codes,alphabet=values,abs_bound=bound,steps=65536,
       source_triples=str(total),wrong_per_output=str(total-1),one_missing=True,
       minimum_changed_coordinates_per_group=2,groups=4,parameters=[1,32768],earned_ops=0)
def stores(panel,plane,left,v):
    import numpy as np
    w=4 if plane else 8
    row,k=np.ogrid[:v.shape[1],:v.shape[2]]
    frag=row//16 if left else 8+row//8
    lane=4*(row%8)+(k//w)%4
    reg=2*(k//(4*w))+(row//8)%2 if left else k//(4*w)
    for j in range(w):
        sel=slice(j,None,w)
        panel[:,plane,frag,lane[:,sel],reg[:,sel]]|=v[:,:,sel].astype('<u4')<<(j*(32//w)+(2 if plane else 0))
def make(segment,index):
    import numpy as np
    need((segment,index) in COORDS,'coordinates')
    a=symbol(np.arange(65280).reshape(510,128),index,8)
    b=symbol(np.arange(32640).reshape(510,64),index,6)
    m=symbol(np.arange(4080).reshape(510,8),index,6)
    meta=np.array(MASK,'<u4')[m]
    desc=np.full((510,9),0x7f7f7f7f,'<u4')
    desc[:,:8]=meta*0x11111111
    x=np.zeros((510,3,16,32,4),'<u4')
    def codes(t):return np.asarray([[LUT.index(v) for v in row] for row in t],dtype='u1')
    ca=np.ones((510,128,64),'u1')
    cb=np.zeros((510,64,128),'u1')
    ca[:,:,16*segment:16*(segment+1)]=codes(UA)[a]
    cb[:,:,32*segment:32*(segment+1)]=codes(UB)[b]
    for left,values in ((True,ca),(False,cb)):
        stores(x,0,left,values)
        # In each group collect even physical positions, then the odd ones.
        s=4 if left else 8
        k=values.reshape(510,values.shape[1],16,s//2,2).swapaxes(-1,-2).reshape(values.shape)
        for h,part in enumerate(np.split(k,2,axis=2)):stores(x,1+h,left,part)
    value=42*(a[:,:,None]-4)+7*b[:,None,:]+np.array(DELTA)[m].repeat(16,axis=1)[:,:,None]
    short=value.astype('<f4')*0.5
    long=np.ldexp(short,15)
    for buf in (x,desc,short,long):buf.flags.writeable=False
    return (x,desc),short,long
def verify(buf,segment,index):
    import numpy as np
    (x,d),short,long=buf
    lut=np.array(LUT,'<f4')
    meta=d[:,:8]&15
    need(np.all(d[:,:8]==meta*0x11111111) and np.all(d[:,8]==0x7f7f7f7f),'metadata')
    a,b=readplane(x,meta,0)
    need(np.all(((a&7)>0).reshape(-1,8).sum(axis=1)==4),'4:8')
    positions=np.arange(128).reshape(16,4,2).swapaxes(1,2).reshape(2,64)
    val=lut[a] @ lut[b].transpose(0,2,1)
    h=np.abs(lut[a]) @ np.abs(lut[b]).transpose(0,2,1)
    need(float(h.max())*65536<2**24 and np.all(val!=0),'range')
    total=np.zeros_like(val)
    for j,t in enumerate(positions):
        y,z=readplane(x,meta,j+1)
        need(np.all(((y&7)>0).reshape(-1,4).sum(axis=1)==2),'reordered 2:4')
        need(np.array_equal(a[:,:,t],y) and np.array_equal(b[:,:,t],z),'paths')
        total+=lut[y] @ lut[z].transpose(0,2,1)
    need(np.array_equal(val,total) and np.array_equal(val/2,short) and np.array_equal(val*16384,long),'outputs')
    need(not np.any(b[:,:,:32*segment]) and not np.any(b[:,:,32*segment+32:]),'single active segment')
    return dict(segment=segment,index=index,hashes=[sha(memoryview(v)) for v in (x,d,short,long)],
        bound=int(h.max()),observed=[int(val.min()),int(val.max())])
def build():
    return dict(proof=proof(),samples=[verify(make(*q),*q) for q in COORDS],
                words=len(COORDS)*2*WORDS,device=False)
if __name__=='__main__':
    f=HERE/'route101.json'
    need(sys.argv[1:] in ([],['--create'],['--replay']),'mode')
    if len(sys.argv)>1:
        raw=enc(build())+b'\n'
        if sys.argv[1]=='--create':
            with f.open('xb') as w:w.write(raw)
        need(raw==f.read_bytes(),'replay')
    v=json.loads(f.read_bytes())
    need(v['proof']==proof() and len(v['samples'])==28 and v['device'] is False,'record')
    print('Addresses',v['proof']['source_triples'],'bound',v['proof']['abs_bound'],'reference words',v['words'])