"""Position checks on the original constant R99 witnesses and on the five new sets."""
import sys, struct, json
from pathlib import Path
from itertools import combinations
from copy import deepcopy
HERE=Path(__file__).resolve().parent
if __name__=='__main__':
    sys.path.insert(0,str(HERE))
import place99 as ref

def f32(x):
    return struct.unpack('<f',struct.pack('<f',x))[0]

def tree(v):
    while len(v)>1:
        ref.need(len(v)%2==0,'balanced tree')
        v=[f32(a+b) for a,b in zip(v[::2],v[1::2])]
    return v[0]

def trial(folder,doc):
    ref.need(ref.source(folder)==doc['programs'],'source')
    origin=json.loads((Path(folder)/'labels99.json').read_bytes())
    layouts=(b'\x11'*8192+bytes(16384))*510
    desc=b''.join(struct.pack('<9I',*[ref.MASKS[(p+i)%6]*0x11111111 for i in range(8)],0x7d7d7d7d)
                  for p in range(510))
    ref.need(origin['inputs']==[ref.sha(layouts),ref.sha(desc)],'constant fixture')
    def physical(panel,row,col):
        line=struct.unpack_from('<9I',desc,panel*36)
        m=line[row//16]&15
        def fp(left,idx,k):
            base=idx//16 if left else 8+idx//8
            lane=4*(idx%8)+(k//8)%4
            reg=2*(k//32)+(idx//8)%2 if left else k//32
            address=24576*panel+512*base+16*lane+4*reg
            word=struct.unpack_from('<I',layouts,address)[0]
            v=(word>>(4*(k%8)))&15
            ref.need(v==1,'unit operand')
            return .5*2**((line[8]&255)-127)
        return sum(fp(True,row,k)*fp(False,col,(k//4)*8+2*((m>>(2*((k//2)%2)))&3)+k%2)
                   for k in range(64))
    unit=physical(0,0,0)
    others=[physical(*addr) for addr in ((0,0,1),(0,0,2),(0,0,3),(0,8,0),(1,0,0))]
    ref.need(unit==1 and all(v==unit for v in others),'old unit')
    center=ref.codes(0,0,0)
    left,right=ref.codes(0,0,2),ref.codes(0,0,3)
    one=ref.codes(0,0,1)
    wrong_single,wrong_pair,inside=0,0,0
    for row in origin['rows']:
        n=row['parts']
        if n not in (4,8,16,32):
            continue
        h=ref.STEPS//n
        patterns=[[f32(unit*h+(2**(i%16+i//16) if t==32769+i//16 else 0)) for i in range(n)]
                  for t in row['params']]
        ref.need([tree(p) for p in patterns]==row['targets'],'old tree targets')
        for i in range(n):
            for j in range(n):
                if i==j:
                    continue
                # Same location, another accumulator index. At least one old seed distinguishes this.
                found=False
                for p in patterns:
                    v=p.copy()
                    v[i]=p[j]
                    found|=tree(v)!=tree(p)
                ref.need(found,'seed')
                inside+=1
            # Same index, another address. Old unit dots and seeds do not depend on the address.
            for t,p in zip(row['params'],patterns):
                seed=2**(i%16+i//16) if t==32769+i//16 else 0
                ref.need(all(tree(p[:i]+[h*w+seed]+p[i+1:])==tree(p) for w in others),'constant source')
            found=False
            for axis,val in enumerate(center):
                v=[h*val]*n
                v[i]=h*one[axis]
                found|=tree(v)!=ref.STEPS*val
            ref.need(found,'changed column')
            wrong_single+=1
        for i,j in combinations(range(n),2):
            delta=[]
            for axis,val in enumerate(center):
                v=[h*val]*n
                v[i],v[j]=h*left[axis],h*right[axis]
                delta.append(tree(v)-ref.STEPS*val)
            ref.need(delta==[0,0,0,0,2*h],'two substitutions')
            wrong_pair+=1
    ref.need((inside,wrong_single,wrong_pair)==(1300,60,650),'exhaustive leaf pairs')
    return inside,wrong_single,wrong_pair

def negative(d):
    n=0
    for key,r in [('source',''),('pins',{}),('version',0),('parts',{}),('n',32769),('device',True),
                  ('words',0),('uniform',[0,0,1]),('combined',[0]*3),('steps',0),('score_credit',1)]:
        bad=deepcopy(d)
        bad[key]=r
        try:
            ref.summary(bad)
        except ValueError:
            n+=1
        else:
            raise RuntimeError(key)
    for row in range(5):
        bad=deepcopy(d)
        bad['files'][row]['range']=[0,0]
        try:
            ref.summary(bad)
        except ValueError:
            n+=1
        else:
            raise RuntimeError('range')
    return n

if __name__=='__main__':
    manifest=json.loads((HERE/'place99.json').read_bytes())
    ref.summary(manifest)
    print(trial(sys.argv[1],manifest),negative(manifest))
