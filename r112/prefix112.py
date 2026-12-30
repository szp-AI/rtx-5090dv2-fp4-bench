"""Check the 31-step chain in integers and export exact intermediate floating-point bytes."""
from pathlib import Path
import sys,json,argparse,base64,gzip
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import taps112 as t
from taps112 import need,sha,enc,HERE,ROOT,FOLDS,K,Q,P,ARGS,WORDS,PAD,B,UNIT
def records(folder):
    spec=t.r.schema()
    source=t.r.scales.p.numeric95
    info=json.loads((ROOT/'r95/inputs95.json').read_bytes())
    dataset,inputs=source.build(folder,info['data']['seeds'],False)
    need(enc(dataset)==enc(info['data']) and len(inputs)==9,'frozen synthetic inputs')
    for i in range(1,9):
        (x,desc),y,n=inputs[i]
        need(n==32768 and y.dtype==np.dtype('<f4') and sha(memoryview(y))==spec['outputs'][i],'anchor')
        yield i,source.a,x,desc,y.reshape(P,WORDS)
def decode(a,x,desc,final):
    av,bv=a.readplane(x,desc[:,:8]&15,0)
    need(av.shape==(P,128,128) and bv.shape==(P,64,128),'matrices')
    mask=((av&7)!=0).reshape(-1,4,2)
    need((mask[:,:,0]==mask[:,:,1]).all() and (mask.sum(axis=(1,2))==4).all(),'paired sparse layout')
    table=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],dtype='<i4')
    lhs=table[av];rhs=table[bv]
    bound=int(abs(lhs).max())*int(abs(rhs).max())*64*65536
    need(bound<2**24 and np.isin(desc[:,8],[0x7f7f7f7f,0x7e7e7e7e]).all(),'exact range')
    factor=np.where(desc[:,8]==0x7f7f7f7f,4,1).astype('<i4')
    unit=np.matmul(lhs,rhs.transpose(0,2,1)).reshape(P,WORDS)
    unit*=factor[:,None]
    need(np.array_equal((unit*4096).astype('<f4').view('<u4'),final.view('<u4')),'dense integer reconstruction')
    return unit,bound
def expected(final,m,rotation,guard=0x96):
    """Return a wall-clock-independent CPU reference for the exact interleaved byte sequence."""
    y=final.reshape(Q,-1).view('<f4')
    need(y.shape==(Q,UNIT//4) and y.flags.c_contiguous and 0<=guard<=255,'input layout')
    w=np.empty(t.size(m),dtype='u1')
    for j,src,dst,n in t.schedule(m,rotation):
        row=w[dst:dst+n]
        if n==PAD:row.fill(guard)
        else:
            k=(src-PAD)//UNIT
            scale=np.float32(t.prefix(j)/4096)
            np.multiply(y[k],scale,out=row.view('<f4'))
    return w
def episode(i,a,x,desc,y):
    rotation=(i-3)%Q
    unit,limit=decode(a,x,desc,y)
    received={m:np.empty(t.size(m),dtype='u1') for m in FOLDS}
    stream={m:0 for m in FOLDS}
    base=np.full(B+2*PAD,0x96,dtype='u1')
    value=base[PAD:-PAD].view('<f4').reshape(P,WORDS)
    z=np.zeros_like(unit)
    hashes=[];different=[]
    for j,(n,resume) in enumerate(ARGS):
        need(resume==int(j>0) and n%8==0,'arguments')
        z+=unit*(n//8)
        value[:]=z
        # Independently check all prefix values and the byte sign for zero.
        test=y*np.float32(t.prefix(j)/4096)
        need(np.array_equal(value.view('<u4'),test.view('<u4')),'prefix')
        hashes.append(sha(memoryview(value)))
        different.append(int(np.count_nonzero(value.view('<u4')!=y.view('<u4'))))
        if j==Q:break
        for m in FOLDS:
            pos=stream[m];dst=received[m]
            # Visit bands by their distance from the first, independently of the plan generator.
            for src in (base[:PAD],base[-PAD:]):
                dst[pos:pos+PAD]=src;pos+=PAD
            loc=(7*rotation+j)%Q
            for _ in range(m):
                at=PAD+loc*UNIT
                dst[pos:pos+UNIT]=base[at:at+UNIT];pos+=UNIT
                loc=(loc+Q//m)%Q
            stream[m]=pos
    need(hashes[-1]==sha(memoryview(y)) and len(set(hashes))==K and different[-1]==0,'trajectory')
    need(len(set(different[:-1]))==1 and different[0]==np.count_nonzero(y),'constant positions')
    result={}
    for m in FOLDS:
        buf=received.pop(m);reference=expected(y,m,rotation)
        need(stream[m]==t.size(m) and np.array_equal(buf,reference),'all returned bytes')
        result[str(m)]=sha(memoryview(buf))
    return dict(index=i,rotation=rotation,bound=limit,nonzero=different[0],prefix=hashes,returned=result)
def simulate(folder,pipe=False):
    out=[]
    for args in records(folder):
        if pipe:
            i,_,_,_,y=args
            data=base64.b64encode(gzip.compress(memoryview(y),mtime=0,compresslevel=1)).decode('ascii')
            print(i,data,flush=True)
        else:
            out.append(episode(*args))
            print('CPU',len(out),'full prefix checks',len(out)*K*P*WORDS,flush=True)
    if pipe:return
    return dict(device=False,layout=sha((HERE/'layout112.json').read_bytes()),source=sha(Path(__file__).read_bytes()),
        count=len(out),prefix_words=len(out)*K*P*WORDS,prefix_bytes=len(out)*sum(t.size(m) for m in FOLDS),results=out)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    mode=ap.add_mutually_exclusive_group(required=True)
    for k in ('write','pipe','verify'):mode.add_argument('--'+k,action='store_true')
    a=ap.parse_args()
    need((HERE/'layout112.json').read_bytes()==enc(t.project())+b'\n','layout')
    q=simulate(a.folder,a.pipe)
    if a.pipe:return
    path=HERE/'prefix112.json'
    data=enc(q)+b'\n'
    if a.write:
        with path.open('xb') as dest:dest.write(data)
    need(path.read_bytes()==data,'reference')
    print('All scheduled prefix bytes including guards',q['prefix_bytes'],sha(data))
if __name__=='__main__':main()
