"""Recompute R61 outputs from the two unscaled K64 planes on one CPU thread.
Checks exactly representable accumulator *boundaries*, not physical execution.
"""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import os
import subprocess
import sys

for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[k]='1'
import numpy as np

SIZES = (1,2,4,8,16,32,64,128,256)
WORDS = 4177920
STRIDE = 10000


def need(ok, why):
    if not ok:
        raise ValueError(why)


def files(root):
    folder = root/'r60'
    def read(p,h):
        raw=p.read_bytes()
        need(not p.is_symlink() and sha256(raw).hexdigest()==h,'source mismatch: '+p.name)
        return raw
    pins=read(folder/'SHA256SUMS','aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708')
    for line in pins.decode().splitlines():
        h,f=line.split('  ')
        read(folder/f,h)
    sys.path.insert(0,str(folder))
    import check_arms
    doc=json.loads(read(root/'r61/host.json',
        'acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96'))
    need(doc['device_run'] is False and len(doc['inputs']['seeds'])==9,'host scope')
    return check_arms,doc['inputs']


def histograms(root,ref):
    helper,inputs=files(root)
    bits,q=helper.attach(ref)
    docs=[]
    for i,(seed,prior) in enumerate(zip(inputs['seeds'],inputs['samples'],strict=True)):
        n=1 if i==0 else 32768
        p,y=q.probe(int(seed)) if not i else q.ref.witness(int(seed),n)
        mat,desc=p
        need(np.isin(desc[:,8], [0x7e7e7e7e,0x7f7f7f7f]).all()
             and (not i or (desc[:,8]==0x7e7e7e7e).all()),'kernel scale guard')
        need(bits.check((p,y,n))==prior and q.check_cross(mat,desc),'pinned outputs')
        s=np.where(desc[:,8]==0x7e7e7e7e,1,2).astype('i4')[:,None,None]
        code=np.empty(y.shape,dtype='i4')
        for start in range(0,len(desc),30):
            part=slice(start,start+30)
            halves=[]
            for plane in (1,2):
                a,b=q.decode64(mat[part,plane],desc[part,:8])
                # Exact signed half-units. Each row has 32 products, at
                # most 32*12*12=4608 in magnitude in integer quarter-units.
                v=a.astype('f8')@b.astype('f8').swapaxes(1,2)
                need(np.all(np.abs(v)<=4608) and np.array_equal(v,v.astype('i4')),'integer split')
                halves.append(v.astype('i4'))
            x,z=halves
            got=((x+z).astype('f8')*(2*n)*s[part]**2/16).astype('<f4')
            need(np.array_equal(got.view('<u4'),y[part].view('<u4')),'K64 pair or scale')
            code[part]=((s[part]*STRIDE+x+4608)*STRIDE+z+4608)
        keys,counts=np.unique(code,return_counts=True)
        bins=[[int(k//STRIDE%STRIDE)-4608,int(k%STRIDE)-4608,int(k//STRIDE**2),int(c)]
              for k,c in zip(keys,counts,strict=True)]
        need(sum(row[-1] for row in bins)==WORDS,'word count')
        docs.append(dict(n=n,bins=bins))
    return docs


def stats(doc):
    n=doc['n']
    x,y,s,count=np.asarray(doc['bins'],dtype=np.int64).T
    need(np.all((s==1)|(s==2)) and count.sum()==WORDS,'scale or volume')
    exact=((x+y)*(2*n)*s*s/16).astype('<f4')
    def total(test):
        return int(count[test].sum())
    with np.errstate(over='ignore'):
        h=exact.astype('<f2').astype('<f4')
    good=np.ones(count.shape,dtype=bool)
    chunks=[]
    # At a group boundary reset the packed C fragment. Within it the
    # desired exact unscaled results are (j*(x+y)+x)/4, (j+1)*(x+y)/4.
    peak=0
    for j in range(1,min(SIZES[-1],2*n)+1):
        for value in ((j-1)*(x+y)+x,j*(x+y)):
            goal=value/4
            good &= (goal.astype('f2').astype('f8')==goal)
        if good.all():
            peak=j
        if j in SIZES:
            chunks.append(total(good))
    chunks += [chunks[-1]]*(len(SIZES)-len(chunks))
    base = dict(nonzero=total(exact!=0),half_exact=total(h==exact),
                bf_exact=total((exact.view('<u4')&65535)==0),chunks=chunks)
    need(total(np.isinf(h))+base['half_exact']==WORDS,'unexpected finite half loss')
    # Diagnostic only. E2M1 hardware need not round this way. Double
    # the serial interval, round each ideal K64 result at the C/D handoff,
    # then widen the group and accumulate the remaining groups in FP32.
    def risk(a,b,truncate):
        width=2 if n==1 else 32
        a=a.astype('<f4')/4
        b=b.astype('<f4')/4
        z=np.zeros_like(a)
        for _ in range(width):
            for operand in (a,b):
                nominal=z+operand
                h=nominal.astype('<f2')
                if truncate:
                    down=np.nextafter(h,np.float16(0))
                    h=np.where(abs(h)>abs(nominal),down,h)
                z=h.astype('<f4')
        fp=np.zeros_like(z)
        for _ in range(2*n//width):
            fp+=z
        fp*=np.where(s==1,0.25,1).astype('<f4')
        return total(fp.view('<u4')!=exact.view('<u4'))
    base['double_serial_model_errors']={tag:[risk(x,y,trunc),risk(y,x,trunc)]
                                         for tag,trunc in (('rne',False),('rtz',True))}
    # Simulate every FP16 handoff and FP32 update of both schedules on
    # each unique dot pair. Only the repeated, identical chunk is cached.
    # The compiled candidate recomputes every MMA, see split_build.py.
    def exact_half(v):
        z=v.astype('<f2').astype('<f4')
        need(np.array_equal(z.view('<u4'),v.view('<u4')),'FP16 fragment mismatch')
        return z
    for planes in (False,True):
        width=(1 if n==1 else 16)*(1+int(planes))
        left=x.astype('<f4')/4
        right=y.astype('<f4')/4
        lo=np.zeros_like(left)
        hi=np.zeros_like(left)
        for _ in range(width):
            lo=exact_half(lo+left)
            if planes:
                hi=exact_half(hi+right)
            else:
                lo=exact_half(lo+right)
        part=lo+hi if planes else lo
        total_fp=np.zeros_like(part)
        need((2*n)%width==0,'tail')
        for _ in range(2*n//width):
            total_fp+=part
        total_fp*=np.where(s==1,0.25,1).astype('<f4')
        need(np.array_equal(total_fp.view('<u4'),exact.view('<u4')),'CPU staged output mismatch')
    return base,dict(bins=len(count),exact_prefix=peak,staged_word_errors=[0,0],
        largest_pair_units=int(np.abs(x+y).max()),largest_half_units=int(np.maximum(abs(x),abs(y)).max()))


def compute(root,ref):
    docs=histograms(root,ref)
    result,extra=zip(*(stats(d) for d in docs),strict=True)
    node=Path(__file__).with_name('half_check.cjs')
    other=json.loads(subprocess.check_output(['node',node],input=json.dumps(docs).encode(),timeout=90))
    need(other==list(result),'independent arithmetic')
    return dict(device_run=False,chunk_k128=SIZES,
                inputs=[dict(index=i,**a,**b) for i,(a,b) in enumerate(zip(result,extra,strict=True))])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('reference',type=Path)
    p.add_argument('--check',type=Path)
    args=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode, 'python -I -B')
    record=compute(args.root.resolve(),args.reference.resolve())
    if args.check:
        need(record==json.loads(args.check.read_bytes()),'changed oracle')
        print('All nine CPU inputs verified. No device execution.')
    else:
        print(json.dumps(record,indent=2))
