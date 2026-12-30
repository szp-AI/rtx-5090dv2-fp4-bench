"""Long and short sparse FP4 scale witnesses with cross-panel labels.
Code coordinates index separate inputs, not timed repetitions.
"""
from pathlib import Path
from hashlib import sha256
from itertools import product,combinations
from collections import Counter
from math import comb
import sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r96').is_dir() else HERE.parent/'release'
R96='ec7440475e169fc26e99922e3ac6dd3c10fdde1961783572c754bdc65119fd11'
def need(ok,why):
    if not ok:raise ValueError(why)
def pin(f,h):
    need(f.is_file() and not f.is_symlink(),'path')
    b=f.read_bytes()
    need(sha256(b).hexdigest()==h,'pin '+f.name)
    return b
for line in pin(ROOT/'r96/SHA256SUMS',R96).decode().splitlines():
    h,name=line.split('  ')
    need(Path(name).name==name,'flat')
    pin(ROOT/'r96'/name,h)
sys.path.insert(0,str(ROOT/'r96'))
import probe96 as base
from probe96 import digest,enc
from layout95 import piece
N=2040
WORDS=4177920
SAMPLES=[(x,k) for x in range(4) for k in range(4)]
def exponent(u):
    need(type(u) is int and 0<=u<16,'symbol')
    return sum(3**j for j in range(4) if (u>>j)&1)-20
def code(i):
    need(type(i) is int and 0<=i<N,'slot')
    t=i%4
    a,b,c=i%16,(i>>4)%16^t,(i>>8)^t
    return tuple(map(exponent,[a,b,c,a^b^c]))
def proof():
    symbols=list(map(exponent,range(16)))
    need(len(set(symbols))==16 and symbols[0]==-20 and symbols[-1]==20,'alphabet')
    need(all((a+b==2*t)==(a==b==t) for a,b,t in product(symbols,repeat=3)),'midpoint')
    labels=[code(i) for i in range(N)]
    need(len(set(labels))==N,'label coverage')
    need(all(len({v[k] for v in labels[p:p+4]})==4 for p in range(0,N,4) for k in range(4)),'within panel')
    # For each subset of coordinates, a target and both ordered sources
    # must lie in the same equality class to produce the target product.
    moments=[]
    for k in range(5):
        same=0
        for subset in combinations(range(4),k):
            bins=Counter(tuple(v[j] for j in subset) for v in labels)
            same+=sum(v**3 for v in bins.values())
        moments.append(same)
    exact=[0]*5
    for k in range(4,-1,-1):exact[k]=moments[k]-sum(comb(j,k)*exact[j] for j in range(k+1,5))
    hist=exact[::-1]
    need(sum(hist)==N**3 and hist[:2]==[N,0] and min(hist)>=0,'all triples')
    same_word=Counter()
    for i in range(0,N,4):
        for e,a,b in product(labels[i:i+4],repeat=3):
            failures=sum(x+y!=2*z for z,x,y in zip(e,a,b))
            same_word[failures]+=1
    need(same_word=={0:N,4:15*N},'all in-panel faults')
    # Single-byte source swap, both sources move together in two warps.
    affected=Counter()
    for w in (0,1):
        for panel,r,c in piece('a69',w):
            for group in range(170):
                p=3*group+panel
                for k in range(8):
                    pos=(p+9*c+k)%4
                    if pos<2:affected[w]+=16
    need(affected=={0:261120,1:261120},'two affected warps')
    # Old full-length inputs had identical bytes inside each scale word.
    # A change confined to n=32768 does not touch the n=1 witness.
    return dict(alphabet=symbols,positions=N,series_hash=digest(enc(labels)),agreement_moments=moments,
        by_failed_inputs=hist,wrong_source_pairs=N**3-N,within_panel_all_four=same_word[4],
        two_warp_example=dict(assignment='a69',indices=[0,1],swap=[0,1],uniform=0,
          short_if_long_only=0,per_long_input=sum(affected.values())),
        selected_coordinates=4,rotations=4,branches=[1,32768],timing_credited=False,device=False)
def make(turn,coord):
    import numpy as np
    need((turn,coord) in SAMPLES,'input')
    (x,d),_,_=base.construct()
    if turn:x[:,0,8:]=np.roll(x[:,0,8:],turn,axis=-1)
    p=np.arange(510)[:,None];col=np.arange(64)[None,:]
    slot=(p+col+col//8+turn)%4
    expo=np.array([code(i)[coord] for i in range(N)],'i4').reshape(510,4)
    d[:,8]=np.ascontiguousarray(127+expo,'u1').view('<u4')[:,0]
    sign=(p//4+col//2)%4
    scalar=np.take_along_axis(expo,slot,axis=1)
    row=np.ldexp(32*np.array([1,.5,-1,-.5],'<f4')[sign],2*scalar)
    short=np.repeat(row[:,None,:],128,axis=1)
    long=np.ldexp(short,15)
    need(short.shape==long.shape==(510,128,64) and np.all(np.isfinite(long)) and np.all(short!=0),'normal')
    need(short.dtype==long.dtype=='<f4','precision')
    for v in [x,d,short,long]:v.flags.writeable=False
    return (x,d),short,long
def physical(buf,turn,coord):
    import numpy as np
    (x,d),short,long=buf
    need(np.all(x[:,1:]==0),'unused planes')
    mask=d[:,:8]&15
    need(np.isin(mask,base.ref.a.MASK).all() and np.array_equal(0x11111111*mask,d[:,:8]),'valid masks')
    a,b=base.ref.a.readplane(x,mask,0)
    lut=np.array([0,.5,1,1.5,2,3,4,6,0,-.5,-1,-1.5,-2,-3,-4,-6],'<f4')
    la=lut[a];lb=lut[b]
    need(np.all((la==0)|(la==1)) and np.isin(lb,[0.,.5,-.5,1.,-1.]).all(),'values')
    shifts=np.arange(4,dtype='u4')*np.uint32(8)
    e=((d[:,8,None]>>shifts)&255).astype('i4')-127
    need(e.tolist()==[[code(4*p+j)[coord] for j in range(4)] for p in range(510)],'exponent representation')
    readback=np.zeros_like(short);swapped=np.zeros_like(short)
    band=np.full((510,64),-1,'i1');words=[]
    for j in range(4):
        l=la[:,:,32*j:32*j+32];r=lb[:,:,32*j:32*j+32]
        need((np.count_nonzero(l,axis=2)==16).all(),'sparse')
        count=np.count_nonzero(r,axis=2)
        need(np.isin(count,[0,32]).all() and np.all(band[count!=0]<0),'stripe')
        band[count!=0]=j
        dot=l @ r.transpose(0,2,1)
        need(np.isin(dot,[-16,-8,0,8,16]).all(),'single power of two')
        mass=np.ldexp(dot,2*e[:,j,None,None])
        readback+=mass
        words.append(int(np.count_nonzero(mass)))
        alt=(j^1) if j<2 else j
        swapped+=np.ldexp(dot,2*e[:,alt,None,None])
    need(np.all(band>=0) and words==[1044480]*4,'one nonzero stripe')
    need(np.array_equal((readback+readback).view('<u4'),short.view('<u4')) and
         np.array_equal((readback*65536).view('<u4'),long.view('<u4')),'both launch branches')
    # Construct the erroneous long output at the literal advertised addresses.
    mixed=long.copy().reshape(170,3,128,64);alt=(swapped*65536).reshape(170,3,128,64)
    for w in (0,1):
        for p,i,j in piece('a69',w):
            v=np.s_[:,p,i*16:(i+1)*16,j*8:(j+1)*8]
            mixed[v]=alt[v]
    wrong=int(np.count_nonzero(mixed.reshape(-1)!=long.reshape(-1)))
    need(wrong==522240,'long-path mutation')
    return band,dict(turn=turn,coordinate=coord,words=words,changed=wrong,mutant=digest(mixed.tobytes()),
        hashes=[digest(q.tobytes()) for q in [x,d,short,long]])
def build():
    import numpy as np
    rows=[];bands=[]
    for t,k in SAMPLES:
        record=make(t,k)
        band,summary=physical(record,t,k)
        rows.append(summary)
        if k==0:bands.append(band)
        else:need(np.array_equal(band,bands[-1]),'coordinate invariant')
    need(np.array_equal(np.sort(np.stack(bands),axis=0),np.broadcast_to(np.arange(4)[:,None,None],(4,510,64))),'all column positions')
    return dict(proof=proof(),cases=rows)
def review(q):
    need(q['proof']==proof() and [(x['turn'],x['coordinate']) for x in q['cases']]==SAMPLES,'roster')
    need(all(x['changed']==522240 and x['words']==[1044480]*4 and x['hashes'][3]!=x['mutant'] for x in q['cases']),'mutants')
    need([len(set(x['hashes'][j] for x in q['cases'])) for j in range(4)]==[4,4,16,16],'factorial')
    need(len(set(h for x in q['cases'] for h in x['hashes'][2:]))==32,'short and long')
    return q
def verified():return review(json.loads((HERE/'witness97.json').read_bytes()))
if __name__=='__main__':
    args=sys.argv[1:]
    if args==['--proof']:print(proof())
    else:
        dest=HERE/'witness97.json'
        if args:
            need(args in (['--build'],['--replay']),'mode')
            raw=enc(review(build()))+b'\n'
            if args==['--build']:
                with dest.open('xb') as f:f.write(raw)
            need(raw==dest.read_bytes(),'cases')
        v=verified()
        print('R97',digest(dest.read_bytes()),len(v['cases'])*2*WORDS,v['proof']['by_failed_inputs'])
