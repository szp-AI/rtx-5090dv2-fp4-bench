"""Distinct UE8M0 bytes for ordered sparse m16n8k128 4X. CPU only."""
import os,sys,json,math,struct,hashlib,itertools
from pathlib import Path
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
ROOT=Path(__file__).resolve().parent
FILE=ROOT/'scale_bytes.json'
P=510;WORDS=P*8192;INPUT=P*(24576+36)
SCALES=((124,125,126,127),(124,125,127,126))
REPEATS=(2,32768,65536)
CODES=(4,8,12,9,13,14)
def need(v,m):
    if not v:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def select(x,c):
    # prmt.b32 with identical inputs, no special mode.
    out=[]
    for i in range(4):
        n=c>>(4*i)&15
        b=x[n&3];out.append((255 if b&128 else 0) if n&8 else b)
    return tuple(out)
def proof():
    h=[[(-1)**((i&j).bit_count()) for j in range(4)]for i in range(4)]
    need([[sum(x*y for x,y in zip(a,b))for b in h]for a in h]==
         [[4*int(i==j)for i in range(4)]for j in range(4)],'invertible column patterns')
    # Exclude sign expansion from the two-selector *output* counts.
    groups=[((127,)*4,),SCALES[:1],SCALES[1:],SCALES]
    single=[];double=[]
    for xs in groups:
        passed=[i for i in range(65536)if all(select(x,i)==x for x in xs)]
        need(all((i&0x8888)==0 for i in passed),'sign replication distinguished')
        single.append(len(passed))
        # Invertibility means the four products must agree separately.
        count=math.prod(sum(all(x[i]+x[j]==2*x[k]for x in xs) for i,j in itertools.product(range(4),repeat=2))for k in range(4))
        double.append(count*16*16)
    need(single==[4096,16,16,16] and double==[16777216,2304,2304,256],'selector counts')
    for c in [0x7654,0x7250,0x3610,0x3254]:
        need(all(select(x,c)==x for x in SCALES),'intended identity')
    return dict(single=single,both=double,single_space=65536,paired_space=4096**2)

def pack(sf):
    import numpy as np
    need(sf in SCALES,'fixture')
    # Write physical 32-bit words directly. The remaining two planes are not
    # read by the K128 mathematical path and contain valid repeated half units.
    m=np.arange(P,dtype=np.int32)[:,None]
    raw=np.full((P,6144),0x11111111,dtype='<u4')
    j=np.arange(1024)[None,:]
    row=16*(j//128)+(j//16)%8+8*(j%2)
    sign=(row+row//3+m%7)%2
    raw[:,:1024]=np.where(sign,0x99999999,0x11111111)
    col=j//16;g=j%4
    parity=((g&col)&1)^(((g&col)>>1)&1)
    raw[:,1024:2048]=np.where(parity^((col//4+m//3)%2),0x99999999,0x11111111)
    desc=np.empty((P,9),dtype='<u4')
    desc[:,:8]=np.array(CODES,dtype=np.uint32)[(m+np.arange(8))%6]*0x11111111
    desc[:,8]=int.from_bytes(bytes(sf),'little')
    return raw.tobytes()+desc.tobytes()

def dots(data):
    import numpy as np
    need(len(data)==INPUT,'input length')
    raw=np.frombuffer(data,'<u4',6144*P).reshape(P,-1)
    desc=np.frombuffer(data,'<u4',offset=P*24576).reshape(P,9)
    code=desc[:,:8]&15
    need(np.isin(code,CODES).all() and np.array_equal(code*0x11111111,desc[:,:8]),'metadata')
    scale=tuple(int(x)for x in desc[0,8].tobytes())
    need(scale in SCALES and (desc[:,8]==desc[0,8]).all(),'scale bytes')
    def get(j,k):
        v=(raw[:,j]>>(4*(k%8)).astype(np.uint32))&15
        need(((v&7)==1).all(),'FP4 half unit')
        return 1-2*(v>>3).astype(np.int16)
    r=np.arange(128)[:,None];k=np.arange(64)[None,:]
    a=get(r//16*128+(r%8)*16+(k//8%4)*4+(k//32)*2+(r//8%2),k).reshape(P,8,16,64)
    c=np.arange(64)[:,None];k=np.arange(128)[None,:]
    b=get(1024+c*16+(k//8%4)*4+k//32,k)
    # Sparse compression retains 16 values in each logical K32 chunk.
    out=[]
    for g in range(4):
        k=np.arange(g*16,(g+1)*16)[None,None,:]
        take=(k//4)*8+((code[:,:,None]>>(2*(k%4//2)))&3)*2+k%2
        need((take//32==g).all(),'scale group')
        dense=b[np.arange(P)[:,None,None],:,take]
        block=(a[:,:,:,g*16:g*16+16]@dense).reshape(P,128,64)
        need((np.abs(block)==16).all(),'dot magnitude')
        out.append(block)
    return scale,out

def sum_groups(groups,sfa,sfb):
    import numpy as np
    acc=np.zeros((P,128,64),dtype=np.int16)
    for part,x,y in zip(groups,sfa,sfb,strict=True):
        need(124<=x<=127 and 124<=y<=127,'test exponent')
        acc+=part*(1<<(x+y-248))
    return acc
def expected(sf):
    import numpy as np
    p=np.arange(P)[:,None,None];r=np.arange(128)[None,:,None];c=np.arange(64)[None,None,:]
    a=1-2*((r+r//3+p%7)%2)
    b=1-2*((c//4+p//3)%2)
    x,y,z,t=[1<<(2*(v-124))for v in sf]
    patterns=np.array([x+y+z+t,x-y+z-t,x+y-z-t,x-y-z+t],dtype=np.int16)
    return 16*a*b*patterns[c%4]
def publish(target,name,data):
    if target:
        with (target/name).open('xb')as f:f.write(data)
    return sha(data)
def one(index,target):
    import numpy as np
    sf=SCALES[index];data=pack(sf)
    actual,groups=dots(data)
    need(actual==sf,'order')
    result=sum_groups(groups,sf,sf)
    need(np.array_equal(result,expected(sf)) and (result!=0).all() and (result%16==0).all(),'full reference')
    # Simulate a broadcast on A in the copied rows of each layout only.
    delta=sum_groups(groups,select(sf,0),sf)!=result
    need(int(delta.sum())==WORDS,'broadcast separation')
    row=(np.arange(128)[None,:,None]//16)
    panel=np.arange(P)[:,None,None]
    masks={'h':(panel%3!=2)&(row%2==1),'v':row%2==1,'q0':row%4<3,'c8x64':row%2==0}
    fault={t:int((delta&v).sum())for t,v in masks.items()}
    need(list(fault.values())==[1392640,2088960,3133440,2088960],'copy masks')
    both=sum_groups(groups,select(sf,0x3200),select(sf,0x3220))
    misses=int(np.count_nonzero(both!=result))
    need(misses==index*WORDS,'compensating pair')
    prefix='set'+str(index)
    digests={}
    for repeat in REPEATS:
        # Multiples of 1/16, bounded exact references. No iteration shortcuts on GPU.
        need(int(abs(result).max())*repeat//16<2**24,'integer oracle range')
        out=np.ldexp(result.astype('<f4'),repeat.bit_length()-1-8)
        need(out.nbytes==4*WORDS and np.isfinite(out).all(),'output')
        digests[str(repeat)]=publish(target,prefix+'-'+str(repeat)+'.f32',out.astype('<f4').tobytes())
    return dict(input=publish(target,prefix+'.bin',data),sf=list(sf),copies=fault,both_bad=misses,
                outputs=digests,units=[int(result.min()),int(result.max())])

def generate(dest=None):
    if dest:dest.mkdir(exist_ok=False)
    return dict(format='e2m1-scale-test-1',inputs=INPUT,words=WORDS,desc_offset=P*24576,
                sets=[one(i,dest)for i in range(2)],selectors=proof(),qualified=None,gpu_runs=0)
if __name__=='__main__':
    import argparse
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--export',type=Path)
    a.add_argument('--write',action='store_true');args=a.parse_args()
    q=generate(args.export)
    if args.write:
        with FILE.open('x',encoding='ascii',newline='\n')as f:json.dump(q,f,sort_keys=True,indent=1);f.write('\n')
    need(q==json.loads(FILE.read_text()),'frozen values')
    print('Two inputs, three lengths, distinct-byte scale tests, CPU only.')
