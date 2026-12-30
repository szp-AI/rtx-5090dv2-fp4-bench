"""Five synthetic input sets for testing the R99 split reductions. CPU only.
Integer FP4 inputs, no score, no device runtime. The manifest check needs only
the Python standard library. Regeneration and full dot products use NumPy.
"""
import argparse, hashlib, json, os, struct, sys
from pathlib import Path
from functools import lru_cache

HERE = Path(__file__).resolve().parent
COMMIT = '59c51679353416a066e5cafec28ff113df10eb7d'
PINS = {
    'selection99.json':'ae26cb42813902fd4b907af9261785417601316cdc75e36b19fb38e65fba9648',
    'labels99.json':'484de4e5fc5aeac4f3908475e6d9fa34249efa67deb3f3d24ee546dd6236c773',
    'split99.py':'5767557532f1b4061db5d8ca34cdc1a148790997cce6f1c29bc75a50761f0cfa',
    'labels99.py':'9c6a85ebd22e6666d23bdc383060575ed84370a04edb34e637933cbfd0d30223'
}
PARTS = {'s04':4,'s08':8,'s16':16,'s32':32,'alt8':8,'grp8':8}
PANEL_BYTES, DESC_BYTES = 12533760, 18360
WORDS, STEPS = 4177920, 65536
MASKS = (4,8,12,9,13,14)
SCALE = 0x7f7f7f7f
TARGETS = {4:[65536,65551], 8:[65536,65791], 16:[65536,131071],32:[65536,131071,196606]}
def need(q,msg):
    if not q:
        raise ValueError(msg)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def source(folder):
    for name,digest in PINS.items():
        f=Path(folder)/name
        need(f.is_file() and not f.is_symlink() and sha(f.read_bytes())==digest,name)
    choices=json.loads((Path(folder)/'selection99.json').read_bytes())
    need(choices['words']==WORDS and choices['device'] is False and choices['measured_TOPS'] is None,'source scope')
    chosen=choices['chosen']
    need(set(chosen)==set(PARTS),'candidate names')
    for name,num in PARTS.items():
        t=chosen[name]
        need(t['case'][2]==num==t['flow']['parts'] and t['threads']==256 and t['checks'][0]==32768,'plan')
        need(t['flow']['fragments']*t['grid']==4080,'coverage')
    labels=json.loads((Path(folder)/'labels99.json').read_bytes())
    for num,targets in TARGETS.items():
        q=next(v for v in labels['rows'] if v['parts']==num)
        need(q['targets']==targets and q['passing_multisets']==1,'source targets')
        need([sha(struct.pack('<f',z)*WORDS) for z in targets]==q['output_digests'],'source uniform words')
    return {k:chosen[k]['digest'] for k in PARTS}

@lru_cache(None)
def atlas():
    # Disjoint groups of 128 row points and 64 column points.
    points=sorted((x*x+y*y,x,y) for x in range(-32,33) for y in range(-32,33) if x*x+y*y<=1024)
    tiles=sorted((points[i+127][0]+points[j+63][0],i//128,j//64)
                 for i in range(0,len(points)-127,128) for j in range(0,len(points)-63,64)
                 if points[i+127][0]+points[j+63][0]<=1022)
    need((len(points),len(tiles),tiles[509])==(3209,598,(954,7,30)),'atlas')
    chosen=tiles[:510]
    pairs=[(i,j) for m,i,j in chosen]
    need(len(set(pairs))==510 and len(set(points))==3209 and all(m<=954 for m,i,j in chosen),'injection')
    return tuple(points),tuple(chosen)

def codes(panel,row,col):
    need(0<=panel<510 and 0<=row<128 and 0<=col<64,'address')
    p,g=atlas()
    _,i,j=g[panel]
    a,x,y=p[i*128+row]
    b,z,t=p[j*64+col]
    return (96+x,96+y,96+z,96+t,2+a+b)

def check_theorem():
    p,g=atlas()
    maximum=2+max(m for m,i,j in g)
    half=1+max(max(p[128*i+127][0],p[64*j+63][0]) for m,i,j in g)
    need(half==901 and maximum==956 and 65**3<WORDS,'integer domain')
    # Each extra in-step product has absolute value <= 6*6. Merge terms share h.
    bound=maximum*(STEPS//min(PARTS.values()))+64*36
    need(bound<2**24 and maximum*max(PARTS.values())<2**24,'accumulation')
    t,u,v=[codes(0,0,c) for c in (0,2,3)]
    diff=[a+b-2*c for a,b,c in zip(u,v,t)]
    need(diff==[0,0,0,0,2],'symmetric substitution')
    rows=[]
    for s in sorted(TARGETS):
        h=STEPS//s
        marks=[[1<<((j%16)+(j//16)) if (j//16)==n else 0 for j in range(s)] for n in range((s+15)//16)]
        columns=list(zip(*marks))
        need(len(set(columns))==s and all(sum(a.bit_count() for a in col)==1 for col in columns),'markers')
        need([STEPS]+[STEPS+sum(r) for r in marks]==TARGETS[s],'uniform source')
        need(sum(sum(r).bit_count() for r in marks)==s,'no carry')
        rows.append([s,h,2*h])
    return dict(points=len(p),eligible=598,panels=len(g),max_side=half,max_unit=maximum,
                partial_bound=bound,merge_bound=maximum*max(PARTS.values()),
                same_code=[list(t),list(u),list(v)],balanced=rows)

def summary(d):
    need(d['version']==1 and d['source']==COMMIT and d['pins']==PINS and d['parts']==PARTS,'reference')
    need(d['device'] is False and d['score_credit']==0 and d['n']==32768 and d['steps']==STEPS,'scope')
    need(d['geometry']==check_theorem() and d['words']==WORDS,'proof')
    need(set(d['programs'])==set(PARTS) and len(d['files'])==5,'cases')
    for i,r in enumerate(d['files']):
        need(r['id']==i and r['range']==([66,125+i%2] if i<4 else [2,956]),'range')
        need(all(len(r[k])==64 and bytes.fromhex(r[k]) for k in ('input','expected')),'digests')
        need(all(0<=v<=WORDS for v in r['differences']) and len(r['differences'])==3,'swaps')
    need(d['combined']==[WORDS]*3 and d['uniform']==[0]*3,'whole address')
    need(len({v['input']for v in d['files']})==len({v['expected']for v in d['files']})==5,'distinct')
    return dict(words=WORDS,files=5,candidates=len(PARTS),scored=False,geometry=d['geometry'],
                matched=5*WORDS*len(PARTS),differences=[r['differences']for r in d['files']])

# Every used value is a nonzero normal E2M1 number.
NIB={1:2,2:4,3:5,4:6,6:7,-1:10}
PAIR={0:(1,-1),1:(2,-1),2:(1,1),3:(2,1),4:(2,2),5:(3,2),6:(3,3),
      7:(4,3),8:(4,4),9:(6,3),10:(6,4),12:(6,6)}

def split(value,count):
    arr=[]
    for _ in range(count):
        digit=10 if value==11 else min(12,value)
        arr.extend(PAIR[digit])
        value-=digit
    need(value==0,'pair budget')
    return arr

@lru_cache(None)
def norm(value):
    need(1<=value<=901,'square range')
    a,b=divmod(value,6)
    v=split(a,14)+split(b,2)
    need(6*sum(v[:28])+sum(v[28:])==value and len(v)==32,'square sum')
    return tuple(v)

def cpu():
    for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','BLIS_NUM_THREADS'):
        os.environ[k]='1'
    import numpy as np
    return np

def vectors(axis):
    np=cpu()
    need(type(axis) is int and 0<=axis<5,'probe')
    p,g=atlas()
    rows=np.array([p[i*128:i*128+128] for _,i,j in g],dtype='<i4')
    cols=np.array([p[j*64:j*64+64] for _,i,j in g],dtype='<i4')
    a=np.ones((510,128,64),dtype='i1')
    b=np.ones((510,64,64),dtype='i1')
    if axis==4:
        table=np.array([[0]*32]+[norm(s) for s in range(1,902)],dtype='i1')
        a[:,:,:32]=table[rows[:,:,0]+1]
        b[:,:,32:]=table[cols[:,:,0]+1]
        a[:,:,32:60]=6
        b[:,:,:28]=6
        grade=rows[:,:,0,None]+cols[:,None,:,0]+2
    else:
        z=(rows if axis<2 else cols)[:,:,axis%2+1]
        vec=a if axis<2 else b
        vec+=(np.arange(64)<(32+z[:,:,None]))
        grade=np.broadcast_to((z[:,:,None] if axis<2 else z[:,None,:])+96,(510,128,64))
    return a,b,grade.astype('<i4')

def pack(axis):
    np=cpu()
    a,active,grade=vectors(axis)
    x=np.zeros((510,3,8192),dtype='u1')
    meta=np.empty((510,9),dtype='<u4')
    meta[:,8]=SCALE
    b=np.ones((510,64,128),dtype='i1')
    for i in range(510):
        m=MASKS[i%6]
        meta[i,:8]=m*0x11111111
        pos=[8*(h//4)+2*((m>>(2*((h//2)%2)))&3)+h%2 for h in range(64)]
        b[i][:,pos]=active[i]
    lut=np.zeros(16,dtype='u1')
    for key,n in NIB.items():
        lut[key&15]=n
    def squash(y):
        v=lut[y&15].reshape(510,-1,2)
        need(np.all(v!=0),'unassigned')
        return v[:,:,0]|(v[:,:,1]<<4)
    x[:,0,:4096]=squash(a.reshape(510,8,2,8,2,4,8).transpose(0,1,3,5,4,2,6))
    x[:,0,4096:]=squash(b.reshape(510,8,8,4,4,8).transpose(0,1,2,4,3,5))
    return x.tobytes()+meta.tobytes(), (grade*STEPS).astype('<f4').tobytes()

def view(raw):
    np=cpu()
    need(len(raw)==PANEL_BYTES+DESC_BYTES,'input length')
    return (np.frombuffer(raw[:PANEL_BYTES],'<u4').reshape(510,3,16,32,4),
            np.frombuffer(raw[PANEL_BYTES:],'<u4').reshape(510,9))

def witness(axis):
    np=cpu()
    raw,y=pack(axis)
    return view(raw),np.frombuffer(y,'<f4').reshape(510,128,64),32768

def readplane(x,d):
    # Inverse using physical addresses, independent of the packing reshapes.
    np=cpu()
    need(np.all(x[:,1:]==0) and np.all(d[:,8]==SCALE),'planes or scale')
    metadata=(d[:,0]&15)
    need(np.array_equal(metadata,np.resize(np.array(MASKS),510)) and
         np.all(d[:,:8]==metadata[:,None]*0x11111111),'masks')
    result=[]
    for n in (128,64):
        i,k=np.ogrid[:n,:8192//n]
        lane=4*(i%8)+(k//8)%4
        if n==128:
            block,reg=i//16,2*(k//32)+(i//8)%2
        else:
            block,reg=8+i//8,k//32
        nib=((x[:,0,block,lane,reg]>>(4*(k%8)))&15).astype('u1')
        need(np.all((nib&7)>=2),'nonzero normal operands')
        if n==128:
            a=np.zeros((510,128,128),dtype='u1')
            selector=(metadata[:,None,None]>>(2*((k//2)%2)))&3
            idx=(k//4)*8+2*selector+k%2
            np.put_along_axis(a,np.broadcast_to(idx,a.shape[:2]+(64,)),nib,axis=2)
            result.append(a)
        else:
            result.append(nib)
    return result

def validate(axis,raw,expected,reader=None):
    np=cpu()
    x,d=view(raw)
    a,b=readplane(x,d)
    if reader is not None:
        r,s=reader(x,d[:,:8]&15,0)
        need(np.array_equal(a,r) and np.array_equal(b,s),'reference coordinates')
        del r,s
    lut=np.array([0,.5,1,1.5,2,3,4,6,0,-.5,-1,-1.5,-2,-3,-4,-6],dtype='<f4')
    actual=lut[a]@lut[b].transpose(0,2,1)
    need(np.array_equal(actual,vectors(axis)[2]),'dot')
    need(len(expected)==WORDS*4,'output size')
    target=np.frombuffer(expected,'<u4').reshape(510,128,64)
    for s in PARTS.values():
        # Leaves identical for a correct program. At every level evaluate a
        # representative pair at each output, retaining binary32 arithmetic.
        cell=np.ldexp(actual,16-(s.bit_length()-1))
        for j in range(s.bit_length()-1):
            cell=cell+cell
        need(np.array_equal(cell.view('<u4'),target),'split output')
    vals=actual.astype('<i4')
    masks=[vals!=vals.reshape(510,128,32,2)[:,:,:,::-1].reshape(vals.shape),
           vals!=vals[:,np.arange(128)^8,:],vals!=np.roll(vals,-1,axis=0)]
    result=dict(id=axis,input=sha(raw),expected=sha(expected),
        range=[int(vals.min()),int(vals.max())],differences=[int(v.sum())for v in masks])
    return result,masks

def run(folder,output=None,reader=None):
    programs=source(folder)
    rows=[]
    merged=None
    for axis in range(5):
        raw,y=pack(axis)
        result,m=validate(axis,raw,y,reader)
        if merged is None:
            merged=m
        else:
            for x,v in zip(merged,m):
                x|=v
        rows.append(result)
        if output is not None:
            for ext,data in (('bin',raw),('f32',y)):
                q=Path(output)/('position%d.%s'%(axis,ext))
                if not q.exists():
                    with q.open('xb') as f:
                        f.write(data)
                need(q.is_file() and not q.is_symlink() and sha(q.read_bytes())==sha(data),'written output')
    ans=dict(version=1,source=COMMIT,pins=PINS,parts=PARTS,device=False,score_credit=0,
        n=32768,steps=STEPS,words=WORDS,programs=programs,geometry=check_theorem(),
        files=rows,combined=[int(v.sum())for v in merged],uniform=[0]*3)
    summary(ans)
    return ans

if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--r99',type=Path)
    arg.add_argument('--write',type=Path)
    opts=arg.parse_args()
    ref=json.loads((HERE/'place99.json').read_bytes())
    if opts.write:
        need(opts.r99 is not None,'--write requires --r99')
        opts.write.mkdir(parents=True,exist_ok=True)
    if opts.r99:
        need(ref==run(opts.r99,opts.write),'regeneration')
    print(json.dumps(summary(ref),separators=(',',':')))
