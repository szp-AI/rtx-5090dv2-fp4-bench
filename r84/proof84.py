"""Integer identities and a small literal tile, using the standard library only."""
from pathlib import Path
from hashlib import sha256
from struct import pack
from itertools import product
import operator,sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build84 import HERE,need,digest,enc
X=[[1,0,0,1],[0,0,1,1],[1,0,0,0],[0,0,0,1],[1,1,0,0],[-1,0,1,0],[0,1,0,-1]]
Y=[[1,0,0,1],[1,0,0,0],[0,1,0,-1],[-1,0,1,0],[0,0,0,1],[1,1,0,0],[0,0,1,1]]
C=[[1,0,0,1,-1,0,1],[0,0,1,0,1,0,0],[0,1,0,1,0,0,0],[1,-1,1,0,0,1,0]]
def algebra():
    count=0
    for dest,left,right in product(range(4),repeat=3):
        r,j=divmod(dest,2);u,v=divmod(left,2);w,t=divmod(right,2)
        value=sum(C[dest][k]*X[k][left]*Y[k][right] for k in range(7))
        need(value==int(r==u and j==t and v==w),'block product')
        count+=1
    need(64*254**2<2**24 and 128*127**2<2**24 and 32768*254**2<2**31,'exact integer budget')
    # Independently varying a single lane of a packed word tests every legal pair.
    pairs=0
    for shift,left,right in product((0,8,16,24),range(1,128),range(1,128)):
        mask=0xff<<shift
        x=(0x017f017f&~mask)|(left<<shift);y=(0x7f017f01&~mask)|(right<<shift)
        norm=x+y;delta=(x+0x80808080-y)^0x80808080
        for k in (0,8,16,24):
            a=x>>k&255;b=y>>k&255
            need(norm>>k&255==a+b and delta>>k&255==(a-b)&255,'packed sum or difference')
        pairs+=1
    return dict(coefficients=count,packed_pairs=pairs,signed_limit=32768*254**2,
                partial_max=64*254**2,full_max=65536*127**2)
def sample(r,k,b):
    # Distinct byte layouts on each side, with explicit range endpoints.
    if r<2:return (1,127)[(r+b+(k//64))%2]
    return 1+(((r+1)*(k+19+7*b)*23)^((k+1)*(k+29)+r*r*(13+b))^(k//7+97*b))%127
def lanes():
    # Start from the output and recover the transposed MMA lane and component.
    used=bytearray(40960);ordered=sha256()
    for row,col in product(range(160),range(256)):
        block=row//80
        warp=2*(col//64)+(col//16)%2
        lane=(col%8)*4+(row%8)//2
        quad=2*((col//32)%2)+(row//40)%2
        j=(row//8)%5
        slot=2*((col//8)%2)+row%2
        idx=(((((block*8+warp)*32+lane)*4+quad)*5+j)*4+slot)
        need(0<=idx<40960 and not used[idx],'collision')
        used[idx]=1
        ordered.update(pack('<6B',block,warp,lane,quad,j,slot))
    need(min(used)==1,'missing word')
    return ordered.hexdigest()
def witness():
    ns=17
    c=[0]*40960
    h=[0]*4096
    checkpoints=[];buffers=[sha256(),sha256()]
    for phase in range(ns):
        def panel(n,index):
            data=[bytes(sample(i,k,index) for k in range(128*phase,128*(phase+1))) for i in range(n)]
            for q in data:buffers[index].update(q)
            return data
        a=panel(160,0);b=panel(256,1)
        xor=[0]*256
        for i,arow in enumerate(a):
            for j,brow in enumerate(b):
                p=i*256+j
                c[p]+=sum(map(operator.mul,arow,brow))
                # Reference order uses the untransposed tile.
                dest=((i//80)*4+j//64)*32+(i%8)*4+j%8//2
                xor[dest]^=c[p]
        for lane,v in enumerate(xor):
            pos=phase%16*256+lane;s=h[pos]
            h[pos]=(((s<<13)&0xffffffff)|(s>>19))^v
        checkpoints.append(digest(pack('<45056I',*c,*h)))
    return dict(algebra=algebra(),positions=lanes(),steps=ns,panels=[q.hexdigest() for q in buffers],
        prefixes=checkpoints,mac=ns*128*40960)
if __name__=='__main__':
    data=witness()
    raw=enc(data)+b'\n';out=HERE/'witness84.json'
    if sys.argv[1:]==['--create']:
        with out.open('xb') as f:f.write(raw)
    else:need(sys.argv[1:]==['--verify'],'mode')
    need(out.read_bytes()==raw,'literal result')
    print('Checked',data['mac'],'integer multiply-adds',data['steps'],'prefixes',data['algebra'])
