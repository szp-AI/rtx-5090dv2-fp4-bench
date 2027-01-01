"""Independent column signs for the existing 28 single-K32 input probes. Synthetic data, CPU only."""
from pathlib import Path
from collections import Counter
import os,sys,json,hashlib
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r105').is_dir() else HERE.parent/'release'
R105='be76af7c93e6e4bba76a3cd30b518bdadbaee3e691b4099ab8a06f0902937de2'
def require(x,label):
    if not x:raise ValueError(label)
def digest(b):return hashlib.sha256(b).hexdigest()
def seal(base,h):
    def read(k,code):
        p=base/k
        require(Path(k).name==k and p.is_file() and not p.is_symlink(),'path')
        b=p.read_bytes()
        require(digest(b)==code,'changed '+k)
        return b
    for line in read('SHA256SUMS',h).decode('ascii').splitlines():
        code,k=line.split('  ');read(k,code)
seal(ROOT/'r105',R105)
sys.path[:0]=[str(HERE),str(ROOT/'r105')]
import plan105 as p,route101 as base
from plan105 import enc,WORDS
def bit(kind,label,j):
    if kind=='walsh':return (label&j).bit_count()%2
    if kind=='five':return (label>>(j%5))&1
    if kind=='two':return ((label//7)>>(j%2))&1
    if kind=='plain':return 0
    raise ValueError('scheme')
def sign_row(kind,label):
    require(type(label) is int and 0<=label<28,'label')
    return [1-2*bit(kind,label,j) for j in range(64)]
def tag(kind,label):
    import numpy as np
    sample=p.lab.ROUTE['samples'][label];segment,index=divmod(label,7)
    require([sample['segment'],sample['index']]==[segment,index],'order')
    (old,d),small,big=p.lab.acquire(sample)
    sig=np.array(sign_row(kind,label),dtype='<i4')
    # The right operand uses fragments 8..15, four consecutive lanes per column.
    # Only toggle existing nonzero codes, and never toggle a padding bit.
    data=old.copy()
    target=np.repeat((sig<0).astype('<u4'),4).reshape(1,8,32,1)
    for plane in range(3):
        x=data[:,plane,8:]
        codes=x if plane==0 else x>>2
        present=(codes|(codes>>1)|(codes>>2))&np.uint32(0x01010101 if plane else 0x11111111)
        x^=(present<<(5 if plane else 3))*target
    short=small*sig.astype('<f4');long=big*sig.astype('<f4')
    for a in (data,short,long):a.flags.writeable=False
    return (data,d),short,long
def replay(kind):
    rows=[]
    for label in range(28):
        values=tag(kind,label)
        row=base.verify(values,*divmod(label,7))
        old=p.lab.ROUTE['samples'][label]
        require(old['bound']==row['bound'] and row['hashes'][1]==old['hashes'][1],'metadata')
        rows.append(row)
    count=[len({x['hashes'][i] for x in rows}) for i in range(4)]
    require(count==[28,7,28,28],'identity')
    return dict(samples=rows,unique=count,words=28*2*WORDS)
def collision_counts():
    import numpy as np
    # Target metadata is left untouched when a different input supplies the operand panel.
    # The de-scaled result modulo 7 equals the nonzero metadata residue times the column sign.
    residue={v%7 for v in base.DELTA}
    require(residue==set(range(1,7)) and WORDS==510*128*64,'residue')
    a=np.array([base.symbol(np.arange(510*128).reshape(510,128),i,8) for i in range(7)])
    b=np.array([base.symbol(np.arange(510*64).reshape(510,64),i,6) for i in range(7)])
    same={};halves={}
    for i in range(7):
        for j in range(7):
            # 42*delta_a + 7*delta_b = 0 iff both differences vanish.
            eq=(a[i]==a[j]).all(axis=1)&(b[i]==b[j]).all(axis=1)
            same[i,j]=int(eq.sum())
            halves[i,j]=[int(eq[s::2].sum()) for s in (0,1)]
    results={}
    for kind in ('plain','two','five','walsh'):
        m=n=0;dist=Counter()
        for u in range(28):
            for v in range(28):
                if u==v:continue
                h=sum(x!=y for x,y in zip(sign_row(kind,u),sign_row(kind,v),strict=True))
                dist[h]+=1
                if h==0:
                    n+=same[u%7,v%7]
                    if u%7==v%7:m+=same[u%7,v%7]
        results[kind]=dict(missed=n,matched_symbol_missed=m,
           distances=[list(k) for k in sorted(dist.items())],min_fixed_metadata_words=min(dist)*128,
           min_replaced_metadata_words=min(min(h,64-h) for h in dist)*128)
    require([results[k]['missed'] for k in results]==[44632,448,0,0],'panel counts')
    require(results['walsh']['distances']==[[32,756]],'balanced')
    n=m=0
    for u in range(28):
        for v in range(28):
            if u==v:continue
            for s in range(2):
                if ((u//7)^(v//7))&(1<<s):continue
                n+=halves[u%7,v%7][s]
                if u%7==v%7:m+=halves[u%7,v%7][s]
    require((n,m)==(15176,14280),'alternating panel signs')
    return dict(alternating_panel=dict(missed=n,matched_symbol_missed=m),words_per_panel=8192,placements=28*27*510,matched_symbol=28*3*510,variants=results)
def build():
    return dict(parent=R105,coverage=collision_counts(),five=replay('five'),walsh=replay('walsh'),
          chosen='walsh',single_device_reading=None,device=False)
def validate():
    raw=(HERE/'columns116.json').read_bytes()
    j=json.loads(raw);require(raw==enc(j)+b'\n' and j['parent']==R105 and j['device'] is False,'catalog')
    return j
if __name__=='__main__':
    require(sys.argv[1:] in (['--write'],['--verify']),'mode')
    data=enc(build())+b'\n'
    if sys.argv[1]=='--write':
        with (HERE/'columns116.json').open('xb') as file:file.write(data)
    require(data==enc(validate())+b'\n','columns')
    print('Two schemes, packed bits and FP32 output verification',digest(data))
