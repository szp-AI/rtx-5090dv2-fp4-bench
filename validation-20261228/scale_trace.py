"""Scale-pair localisation for existing sparse FP4 outputs. Synthetic data only. No device APIs."""
from pathlib import Path
from collections import Counter
import json,hashlib,itertools,struct,sys
HERE=Path(__file__).resolve().parent
OUT=HERE/'scale_trace.json'
N=2040
R97='51b59415060b98ffa5596ac4a73748adc4ce3cb51ee3e572c72a29803ab33130'
SRC='bc2a4efd7f0787ba62365d24b7ebe2d376ead10268c45ed7264980af2c81bda3'
MASK=(4,8,12,9,13,14)
def need(ok,why):
    if not ok:raise ValueError(why)
def packed(z):return json.dumps(z,sort_keys=True,separators=(',',':')).encode()
def digest(b):return hashlib.sha256(b).hexdigest()
def bind():
    need(digest((HERE/'six_scale_h.cu').read_bytes())==SRC,'H source')
def old(i):
    t=i%4
    a,b,c=i%16,(i//16)%16^t,(i//256)^t
    return [sum(3**j for j in range(4) if u&(1<<j))-20 for u in (a,b,c,a^b^c)]
def combined(labels,i,j):
    return [x+y for x,y in zip(labels[i],labels[j])]
def baseline():
    labels=[old(i) for i in range(N)]
    series=digest(packed(labels))
    need(series=='6c22742cba1b2108aa726a1d43e1b0d06dc951df76cad0c63474dd07b37a4b00','old labels')
    # Individual digits range from 0 to 40. A sum needs no carry in base 81.
    items=[sum((v+20)*81**k for k,v in enumerate(row)) for row in labels]
    counts=Counter(x+y for i,x in enumerate(items) for y in items[i:])
    freq=Counter(counts.values())
    need(all(counts[2*x]==1 for x in items),'old correct targets keep full detection')
    need(sum(a*b for a,b in freq.items())==N*(N+1)//2,'old coverage')
    need(counts[items[0]+items[1103]]==max(freq) and items[0]+items[1103]==items[1]+items[1102],'old pair')
    return dict(series=series,classes=len(counts),frequencies=[list(v) for v in sorted(freq.items())],
        collided_pairs=sum(v for v in counts.values() if v>1),target_classes=N,
        max_class=max(freq),example=combined(labels,0,1103),source=R97)
def label(n):
    j,a=divmod(n,47)
    b=(j+7*a)%47
    f=(a,b,(a*a-b*b)%47,2*a*b%47)
    return f+(sum(f)%47,)
def fits(row):
    return all(len(set((x+y)%47 for i,x in enumerate(col) for y in col[i:]))==len(row)*(len(row)+1)//2 for col in zip(*row))
def assign():
    bag=list(map(label,range(47*47)))
    allrows=[]
    for p in range(510):
        row=[]
        for j in range(4):
            for k,u in enumerate(bag):
                if fits(row+[u]):
                    row.append(bag.pop(k))
                    break
            else:raise ValueError((p,j))
        allrows.extend(row)
    return allrows
LABELS=[tuple(x-23 for x in row) for row in assign()]
def signatures():
    need(len(set(LABELS))==N and all(fits(LABELS[i:i+4]) for i in range(0,N,4)),'same panel')
    need(all((a+b+c+d-y+69)%47==0 for a,b,c,d,y in LABELS),'fifth coordinate')
    seen=bytearray(47**4)
    n=0
    for i,(a,b,c,d,_) in enumerate(LABELS):
        for e,f,g,h,_ in LABELS[i:]:
            key=(((a+e)%47*47+(b+f)%47)*47+(c+g)%47)*47+(d+h)%47
            need(not seen[key],'pair collision')
            seen[key]=1
            n+=1
    need(n==N*(N+1)//2==sum(seen),'all unordered pairs')
    sample=[combined(LABELS,i,j) for i,j in [(0,1103),(1,1102)]]
    return dict(labels=digest(packed(LABELS)),classes=n,examples=sample,
        panels=510,positions=N,distinct_within_panel=10,coordinates=5,
        coordinate_range=[list((min(q),max(q))) for q in zip(*LABELS)])
def decode_terms(terms):
    need(len(terms)==5 and terms.count(None)<=1,'at most one omitted observation')
    need(all(q is None or type(q) is int and -46<=q<=46 for q in terms),'invalid exponent sum')
    # Each position has unique first two coordinates (mod 47).
    slots={(u%47,v%47):i for i,(u,v,*_) in enumerate(LABELS)}
    rem=list(terms)
    if None in rem:
        k=rem.index(None)
        rem[k]=0
        rem[k]=(sum(rem[:4])+138 if k==4 else rem[4]-138-sum(rem[:4]))%47
    a,b=rem[:2]
    matches=[]
    for i,(u,v,*_) in enumerate(LABELS):
        j=slots.get(((a-u)%47,(b-v)%47))
        if j is None or j<i:continue
        row=combined(LABELS,i,j)
        if all(t is None or t==s for t,s in zip(terms,row)):matches.append((i,j))
    need(len(matches)==1,'no fixed source pair')
    return matches[0]
def geometry(p,col,rot,n):
    need(all(type(x) is int and 0<=x<limit for x,limit in ((p,510),(col,64),(rot,4))),'position')
    need(type(n) is int and n in (1,32768),'branch')
    target=4*p+(p+col+col//8+rot)%4
    pat=(p//4+col//2)%4
    return target,pat>>1,5-(pat&1)+(15 if n==32768 else 0)
def locate(p,col,rot,n,words):
    target,sign,exp=geometry(p,col,rot,n)
    terms=[]
    for u in words:
        if u is None:terms.append(None);continue
        need(type(u) is int and 0<=u<2**32 and u>>31==sign and u%2**23==0,'unexpected sign or mantissa')
        e=(u>>23)&255
        need(0<e<255,'expected finite normal')
        terms.append(e-127-exp)
    pair=decode_terms(terms)
    return dict(expected=target,sources=list(pair),observations=len(terms)-terms.count(None),
        agrees=pair==(target,target),hypothesis_only=True)
def simulate(p,col,rot,n,i,j):
    _,sign,e=geometry(p,col,rot,n)
    return [(sign<<31)|((127+e+q)<<23) for q in combined(LABELS,i,j)]
def selftest():
    runs=0
    for z,(i,j) in enumerate([(0,0),(0,1103),(1,1102),(2039,2039),(1,0),(16,1901),(974,975),(1380,1379)]):
        p,col,rot=(z*103)%510,(z*11)%64,z%4
        for n in (1,32768):
            inp=simulate(p,col,rot,n,i,j)
            for omit in (-1,0,1,2,3,4):
                out=locate(p,col,rot,n,[None if a==omit else q for a,q in enumerate(inp)])
                need(out['sources']==sorted([i,j]),'decoder')
                runs+=1
    v=simulate(0,0,0,1,0,1103)
    errors=0
    for bad in [[],v[:4],[None,None]+v[2:]]+[[q]+v[1:] for q in [0,1,2**23-1,0x7f800000,
            0x7fc00000,v[0]^1,v[0]^0x80000000,v[0]+2**23,True,-2,2**32]]:
        try:locate(0,0,0,1,bad)
        except ValueError:errors+=1
        else:raise ValueError('invalid probe accepted')
    # 47 added to just one sum could evade a residue-only comparison.
    try:decode_terms([24,-3,-3,-42,-27])
    except ValueError:errors+=1
    else:raise ValueError('residue alias')
    return dict(positive=runs,rejections=errors)
def inputs(rot,coord):
    """Produce packed full-size CPU arrays for one actual layout, without submitting any kernels."""
    import numpy as np
    need(type(rot) is type(coord) is int and 0<=rot<4 and 0<=coord<5,'test input')
    x=np.zeros((510,3,16,32,4),'<u4')
    d=np.empty((510,9),'<u4')
    x[:,0,:8]=0x22222222
    p=np.arange(510)[:,None];c=np.arange(64)[None,:]
    d[:,:8]=np.array(MASK,dtype='<u4')[(p+np.arange(8))%6]*np.uint32(0x11111111)
    d[:,8]=np.ascontiguousarray([row[coord]+127 for row in LABELS],'u1').view('<u4')
    band=(p+c+c//8+rot)%4
    sign=(p//4+c//2)%4
    active=np.array([0x22222222,0x11111111,0xaaaaaaaa,0x99999999],'<u4')[sign]
    for j in range(4):
        x[:,0,8:,:,j]=np.repeat(np.where(band==j,active,0),4,axis=1).reshape(510,8,32)
    x.flags.writeable=d.flags.writeable=False
    return x,d
def physical(rot,coord):
    """Unpack the sparse and dense operands from their byte positions and recompute K32 dots."""
    import numpy as np
    x,d=inputs(rot,coord)
    raw=x.reshape(510,6144)
    need(not np.any(raw[:,2048:]),'unused planes')
    meta=d[:,:8]&15
    need(np.isin(meta,MASK).all() and (d[:,:8]==meta*0x11111111).all(),'ordered metadata')
    lut=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],dtype='f4')/2
    r=np.arange(128)[:,None];i=np.arange(64)[None,:]
    c=np.arange(64)[:,None];k=np.arange(128)[None,:]
    addr=(r//16)*128+(r%8)*16+(i//8%4)*4+(i//32)*2+r//8%2
    a=lut[(raw[:,addr]>>(4*(i%8)).astype('<u4'))&15]
    b=lut[(raw[:,1024+c*16+(k//8%4)*4+k//32]>>(4*(k%8)).astype('<u4'))&15]
    need((a==1).all(),'A units')
    dense=np.zeros((510,128,128),dtype='f4')
    # Each ordered 4:8 group keeps the two pairs addressed by the nibble.
    for u in range(2):
        ix=(meta[:,np.arange(128)//16,None]>>(2*u))&3
        dst=8*np.arange(16)[None,None,:]+2*ix
        for j in range(2):
            np.put_along_axis(dense,dst+j,a[:,:,2*u+j::4],2)
    need((np.count_nonzero(dense,axis=2)==64).all(),'sparsity')
    sf=((d[:,8,None]>>(8*np.arange(4,dtype='u4')))&255).astype('i4')-127
    need(sf.ravel().tolist()==[row[coord] for row in LABELS],'scale table')
    p=np.arange(510);cross=p//3*3+2
    actual=np.zeros_like(b[:,:,:64]).repeat(2,axis=1)
    altered=np.zeros_like(actual)
    exposure=[]
    for j in range(4):
        part=slice(32*j,32*(j+1))
        term=dense[:,:,part] @ b[:,:,part].transpose(0,2,1)
        need(np.isin(term,[0,8,-8,16,-16]).all(),'single-step values')
        exposure.append(int(np.count_nonzero(term)))
        actual+=np.ldexp(term,2*sf[:,j,None,None])
        altered+=np.ldexp(term,(sf[cross,j]+sf[:,j])[:,None,None])
    need(exposure==[1044480]*4,'K32 positions')
    # H mutation: only d[2:4] of the first two panels read the third panel on side A.
    fault=actual.copy()
    fault.reshape(170,3,8,16,64)[:,:2,1::2]=altered.reshape(170,3,8,16,64)[:,:2,1::2]
    changed=int(np.count_nonzero(fault!=actual))
    need(np.isfinite(actual).all() and (actual!=0).all(),'nonzero expected')
    hashes=[digest(x.tobytes()),digest(d.tobytes())]
    for n,rep in [(1,2),(32768,65536)]:
        raw_y=actual*np.float32(rep)
        raw_bad=fault*np.float32(rep)
        need((np.isfinite(raw_y)&(raw_y!=0)&np.isfinite(raw_bad)&(raw_bad!=0)).all(),'output range')
        need(raw_y.dtype==np.dtype('<f4') and (raw_y==raw_y[:,0:1]).all(),'dtype and rows')
        need(np.count_nonzero(raw_y!=raw_bad)==changed,'same changed locations')
        hashes.extend(digest(y.tobytes()) for y in (raw_y,raw_bad))
    return dict(rot=rot,coord=coord,hashes=hashes,changed=changed)
def brief(q):
    return dict(peak=q['old']['max_class'],original=q['old']['classes'],count=q['current']['classes'],
                same=q['old']['example'],values=q['current']['examples'])
def core():
    bind()
    return dict(old=baseline(),current=signatures(),tests=selftest(),h=SRC,device=False,timed=False)
def summary():
    q=core()
    q['cases']=[physical(i,j) for i in range(4) for j in range(5)]
    q['words']=40*4177920
    return q
def replay97(filename):
    """Regenerate the old scale challenge and compare with the archived CPU reference digests."""
    import numpy as np
    data=Path(filename).read_bytes()
    need(digest(data)==R97,'R97 reference')
    q=json.loads(data)
    need(q['proof']['series_hash']==baseline()['series'],'R97 label set')
    legacy=np.array([old(i) for i in range(N)],'i4').reshape(510,4,4)
    p=np.arange(510)[:,None];col=np.arange(64)[None,:]
    pat=(p//4+col//2)%4
    gain=np.array([32,16,-32,-16],'<f4')[pat]
    need(len(q['cases'])==16,'R97 count')
    for i,rec in enumerate(q['cases']):
        t,d=divmod(i,4)
        need([t,d]==[rec['turn'],rec['coordinate']],'R97 order')
        x,des=inputs(t,d)
        new=des.copy()
        new[:,8]=np.ascontiguousarray(127+legacy[:,:,d],dtype='u1').view('<u4').ravel()
        quarter=(p+col+col//8+t)%4
        power=legacy[p,quarter,d]
        y=np.broadcast_to(np.ldexp(gain,2*power)[:,None,:],(510,128,64))
        out=[digest(a.tobytes()) for a in (x,new,y,np.ldexp(y,15))]
        need(out==rec['hashes'],'R97 inputs or outputs')
    print('Reproduced 16 R97 packed inputs and both branches.')
def trace(command):
    need(len(command)==9,'p col rot n word0 ... word4 (hex FP32; ? for absent)')
    args=list(map(int,command[:4]))
    print(json.dumps(locate(*args,[None if x=='?' else int(x,16) for x in command[4:]])))
if __name__=='__main__':
    args=sys.argv[1:]
    if args[:1]==['--decode']:trace(args[1:])
    elif len(args)==2 and args[0]=='--compare':replay97(args[1])
    elif args==['--host'] or args==['--build']:
        raw=packed(summary())+b'\n'
        if args==['--build']:
            with OUT.open('xb') as file:file.write(raw)
        need(raw==OUT.read_bytes(),'host replay')
        print('Host only. 167116800 reference words and the same number of simulated faulty words.',digest(raw))
    else:
        need(args==['--verify'],'choose --verify, --host or --decode')
        q=json.loads(OUT.read_bytes())
        cases=q.pop('cases')
        need(q.pop('words')==40*4177920 and q==core(),'summary')
        need([(r['rot'],r['coord']) for r in cases]==list(itertools.product(range(4),range(5))),'cases')
        need(all(0<r['changed']<=1392640 and len(r['hashes'])==6 for r in cases),'changes')
        print('Pair enumeration only',q['old']['classes'],q['current']['classes'])
