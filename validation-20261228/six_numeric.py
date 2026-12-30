"""Host-only numerical oracle for six fragments per warp and the existing R61 input layout."""
import sys,json,os
from pathlib import Path
from hashlib import sha256
for key in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS']:os.environ[key]='1'
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import WORDS,OPS,EPOCH,M,sha,need,encode,read
import six_build as b
import panel_replay as pr
FIX=[(0,False),(EPOCH-1,True),(EPOCH+9,True)]
def synth(index,mixed):
    import numpy as np
    epoch,shot=divmod(index,EPOCH)
    w,y=pr.compose(shot,epoch)
    raw=bytearray(w)
    expected=np.frombuffer(y,dtype='<f4').reshape(M,128,64).copy()
    if mixed:
        for i in range(M):
            if i%2==0:
                pos=M*24576+i*36+32
                raw[pos:pos+4]=bytes([126])*4
                expected[i]/=4
    return raw,expected
def decode(data):
    import numpy as np
    need(len(data)==M*(24576+36),'physical input length')
    panel=np.frombuffer(data,dtype='<u4',count=6144*M).reshape(M,6144)
    desc=np.frombuffer(data,dtype='<u4',offset=24576*M).reshape(M,9)
    sf=desc[:,8]
    need(np.isin(sf,[0x7e7e7e7e,0x7f7f7f7f]).all(),'uniform four scales per panel')
    mask=desc[:,:8]&15
    need(np.isin(mask,pr.CODES).all() and np.array_equal(desc[:,:8],mask*0x11111111),'ordered metadata')
    def take(idx,nib,allowed):
        raw=((panel[:,idx]>>(4*nib.astype(np.uint32)))&15).astype(np.int16)
        need(np.isin(raw,allowed).all(),'nonzero packed values')
        return (raw%8)*(1-2*(raw//8))
    r=np.arange(128)[:,None];k=np.arange(64)[None,:]
    idx=(r//16)*128+(r%8)*16+(k//8%4)*4+(k//32)*2+r//8%2
    a=take(idx,k%8,[1,9]).reshape(M,8,16,64)
    c=np.arange(64)[:,None];z=np.arange(128)[None,:]
    idx=1024+c*16+(z//8%4)*4+z//32
    dense=take(idx,z%8,[1,2,9,10]).reshape(M,8,8,128)
    return a,dense,mask,np.where(sf==0x7e7e7e7e,0.25,1).astype(np.float32)
def compute(bundle,m):
    import numpy as np
    a,bmat,mask,sf=bundle
    out=np.zeros((M,8,16,8,8),dtype=np.int16)
    written=np.zeros((M,8,8),dtype=np.uint8)
    lanes=np.arange(32)[:,None];comp=np.arange(4)[None,:]
    row=lanes//4+8*(comp//2);col=(lanes%4)*2+comp%2
    need(set((8*row+col).ravel())==set(range(128)),'lane coverage')
    for w in range(32):
        for p,r,c in b.locations(m,w):
            g=np.arange(p,M,3)
            k=np.arange(64)[None,:]
            code=mask[g,r,None]
            select=(k//4)*8+((code>>(2*(k%4//2)))&3)*2+k%2
            left=a[g,r]
            right=bmat[g[:,None,None],c,np.arange(8)[None,:,None],select[:,None,:]]
            # Quarter units, integer exact for the approved synthetic fixture.
            dot=left @ right.swapaxes(-2,-1)
            need(dot.shape==(170,16,8) and (abs(dot)<=128).all(),'exact single step')
            out[g[:,None,None],r,row,c,col]=dot[:,row,col]
            written[g,r,c]+=1
    need((written==1).all() and (out!=0).all(),'one result per physical word')
    return out.reshape(M,128,64).astype(np.float32)*sf[:,None,None]
def replay(index,mixed):
    import numpy as np
    raw,expected=synth(index,mixed)
    inputs=decode(raw)
    check=expected*(2/65536)
    hashes=[sha(raw),sha(check.tobytes()),sha(expected.tobytes())]
    need(expected.size==WORDS and 2*WORDS*128*65536==OPS,'fixed job')
    for layout in 'hv':
        result=compute(inputs,layout)
        for rounds,target in [(2,check),(65536,expected)]:
            actual=(result*(rounds/4)).astype('<f4',copy=False)
            need(np.array_equal(actual.view('<u4'),target.view('<u4')),'synthetic result')
    return [index,mixed,*hashes]
def main():
    data=dict(format='six-numeric-1',cases=[replay(i,b) for i,b in FIX],words=WORDS,ops=OPS,
        layouts=2,iterations=[2,65536],matches=WORDS*2*2*len(FIX),throughput=None,hardware=None)
    path=root/'six_numeric.json'
    if '--write' in sys.argv:
        with path.open('xb') as f:f.write(encode(data)+b'\n')
    need(read(path)==data,'reference record')
    print('Verified',data['matches'],'model output words with two routes, both lengths and three inputs.')
if __name__=='__main__':main()
