"""Cross-check the CPU packer and the reference using independent finite cases."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matrix84 as x,proof84 as p
from matrix84 import HERE,np,need,digest,sha
def tile(panel,how_many):
    return np.tile(panel,(how_many,1))
def compare(a,b,ref):
    x.verify_pack(a,b,*x.pack(a,b))
    got=x.reference(a,b,True)
    need(got.shape==(170,45056) and got.dtype.str=='<u4','shape')
    need((got==got[:1]).all() and sha(got[0])==ref,'literal mismatch')
    return sha(got[0])
def small():
    doc=json.loads((HERE/'witness84.json').read_bytes())
    for steps in [1,2,17]:
        def literal(n,index):
            x=np.fromiter((p.sample(i,k,index) for i in range(n) for k in range(128*steps)),
                dtype='u1',count=n*steps*128).reshape(n,-1)
            if steps==17:
                ordered=x.reshape(n,steps,128).transpose(1,0,2).copy()
                need(sha(ordered)==doc['panels'][index],'witness input')
            return x
        ref=doc['prefixes'][steps-1]
        compare(tile(literal(160,0),17),tile(literal(256,1),10),ref)
        print('literal prefix',steps,'tiles',170,flush=True)
def extremes():
    def panel(n,offset,delta):
        i,k=np.indices((n,8))
        high=((i*7+3*k+i*k*5+offset)%31)<16
        high[0]=True;high[delta]=True
        high[1]=True;high[delta+1]=False
        high[2]=False;high[delta+2]=True
        high[3]=False;high[delta+3]=False
        return (1+126*high).astype('u1')
    a=panel(160,4,40);b=panel(256,21,32)
    # Four K128 steps repeat. Each half of 64 bytes per row is constant.
    m=np.zeros((160,256),dtype='<u8')
    increments=[]
    for j in range(0,8,2):
        outer=lambda k:a[:,k,None].astype('<u8')*b[None,:,k].astype('<u8')
        increments.append(64*(outer(j)+outer(j+1)))
    row,col=np.indices(m.shape)
    groups=((row//80*4+col//64)*32+row%8*4+(col%8)//2).reshape(-1)
    need(np.all(np.bincount(groups)==160),'ownership')
    members=groups.argsort().reshape(256,160)
    history=np.zeros((16,256),dtype='<u4')
    for step in range(512):
        m+=increments[step%4]
        v=np.bitwise_xor.reduce(m.ravel()[members],axis=1)
        h=history[step%16].astype('<u8')
        history[step%16]=((h*8192+h//524288)^v)&0xffffffff
    need(m.max()==65536*127**2 and m.min()==65536 and np.count_nonzero(history)>0,'extreme inputs')
    ref=digest(m.astype('<u4').tobytes()+history.tobytes())
    def expand(panel,n):
        return np.tile(panel.repeat(64,axis=1),(n,128))
    compare(expand(a,17),expand(b,10),ref)
    print('upper and lower limits',int(m.max()),int(m.min()),'nonzero history',int(np.count_nonzero(history)),ref)
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolation')
    if sys.argv[1:]==['--quick']:small()
    elif sys.argv[1:]==['--limits']:extremes()
    else:raise ValueError('mode')
