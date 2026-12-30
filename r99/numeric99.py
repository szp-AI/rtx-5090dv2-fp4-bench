"""Regenerate partial sums and check the step-by-step exactness bound on CPU."""
from pathlib import Path
import sys,os,json
for key in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS']:os.environ[key]='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from labels99 import HERE,ROOT,pin,weights,markers,witness,PARTS,book,enc,sha,need,WORDS,STEPS
from split99 import reductions
for line in pin(ROOT/'r97/SHA256SUMS','965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb').decode().splitlines():
    h,f=line.split('  ')
    need(Path(f).name==f,'file')
    pin(ROOT/'r97'/f,h)
sys.path.insert(0,str(ROOT/'r97'))
import witness97 as cross
import layout86 as layout
SAMPLES=json.loads(pin(ROOT/'r95/inputs95.json','e182b3f153606ab0a65682d8414872c8ba54df473e2b7e9212cb826658565c42'))['data']['samples']

def compare(single,y,reps):
    import numpy as np
    need(single.shape==(510,128,64) and y.shape==single.shape and single.dtype==y.dtype=='<f4','shape')
    need(np.isfinite(single).all() and reps in (2,STEPS),'normal')
    # At each level all unmarked partials for this output are exactly
    # equal. Evaluate one representative per level, then compare every word.
    target=y.view('<u4');summaries=[]
    for s in PARTS:
        if reps==2:trial=single+single
        else:
            trial=np.ldexp(single,16-(s.bit_length()-1))
            for k in range(s.bit_length()-1):trial=trial+trial
        need(np.array_equal(target,trial.view('<u4')),'reduced result')
        summaries.append(sha(trial.tobytes()))
    need(len(set(summaries))==1,'digest')
    return summaries[0]
def regular(folder,j):
    import numpy as np
    r=SAMPLES[j];raw=(folder/('test'+str(j)+'.bin')).read_bytes()
    need(len(raw)==12552120 and [sha(raw[:12533760]),sha(raw[12533760:])]==r['input_sha256'],'input')
    x=np.frombuffer(raw[:12533760],'<u4').reshape(510,3,16,32,4)
    d=np.frombuffer(raw[12533760:],'<u4').reshape(510,9)
    a,b=layout.readplane(x,d[:,:8]&15,0)
    # Integer half units, with <=64 active terms. Strict <2^24 on this corpus.
    lut=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],'<f4')
    left=lut[a];right=lut[b]
    n=2*r['rounds']
    bound=int(np.abs(left).max())*int(np.abs(right).max())*64*n
    need(0<bound<2**24 and np.isin(d[:,8],[0x7f7f7f7f,0x7e7e7e7e]).all(),'step bound')
    value=np.matmul(left,right.transpose(0,2,1))
    factor=np.where(d[:,8]==0x7f7f7f7f,0.25,0.0625).astype('<f4')[:,None,None]
    single=value*factor
    target=np.ldexp(single,1 if j==0 else 16)
    need(compare(single,target,n)==r['output_sha256'],'ordinary words')
    return dict(max_units=bound,words=target.size,output=sha(target.tobytes()))
def tagged():
    import numpy as np
    rows=[]
    (x,d),_,_=witness(1,32768)
    a,b=layout.readplane(x,d[:,:8]&15,0)
    need(np.all(b==1) and np.isin(a,[0,1]).all() and np.all(a.sum(axis=2)==64) and np.all(d[:,8]==0x7d7d7d7d),'nonzero K128')
    need(np.all(np.matmul(a.astype('<f4'),b.astype('<f4').transpose(0,2,1))==64),'unit dots')
    for info in book()['rows']:
        s=info['parts']
        for t,h in zip(info['params'],info['output_digests']):
            _,y,_=witness(s,t)
            init=np.array(weights(s,t),'<f4');cur=init.copy()
            for k in range(STEPS//s):cur+=np.float32(1)
            need(np.array_equal(cur,init+np.float32(STEPS//s)) and float(cur.max())*64<2**24,'updates')
            for i,j in reductions(s):cur[i]+=cur[j]
            need(np.all(y==cur[0]) and sha(y.tobytes())==h,'tagged total')
            rows.append(h)
    return rows
def run(folder):
    sample=[regular(folder,j) for j in range(len(SAMPLES))]
    tagged_out=tagged()
    extra=[]
    for q in cross.verified()['cases']:
        x,a,b=cross.make(q['turn'],q['coordinate'])
        # Every nonzero product belongs to one K32 segment. Inside it
        # the terms have the same magnitude and sign. 16*65536 < 2^24.
        band,replay=cross.physical((x,a,b),q['turn'],q['coordinate'])
        need(q==replay,'independent coordinates')
        vals=[compare(a/2,a,2),compare(a/2,b,STEPS)]
        need(vals==q['hashes'][2:],'scale')
        extra.extend(vals)
    return dict(ordinary=sample,cross=extra,marked=tagged_out,word_comparisons=WORDS*(len(PARTS)*(len(sample)+len(extra))+len(tagged_out)),
                credited=0,device=False)
def review(q):
    need(len(q['ordinary'])==9 and all(x['words']==WORDS and 0<x['max_units']<2**24 and
           x['output']==v['output_sha256'] for x,v in zip(q['ordinary'],SAMPLES)),'samples')
    need(q['cross']==[h for x in cross.verified()['cases'] for h in x['hashes'][2:]],'scale tests')
    need(q['marked']==[h for y in book()['rows'] for h in y['output_digests']],'markers')
    need(q['device'] is False and q['credited']==0 and q['word_comparisons']==259*WORDS,'comparisons')
    print('CPU word comparisons',q['word_comparisons'])
if __name__=='__main__':
    target=HERE/'numeric99.json'
    if len(sys.argv)==2:
        out=run(Path(sys.argv[1]));review(out)
        if not target.exists():
            with target.open('xb') as f:f.write(enc(out)+b'\n')
        need(target.read_bytes()==enc(out)+b'\n','CPU replay')
    else:
        need(len(sys.argv)==1,'options');review(json.loads(target.read_bytes()))
