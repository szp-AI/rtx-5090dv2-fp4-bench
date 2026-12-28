"""Verify the proposed six-fragment indexing and integer results without a CUDA context."""
import sys
import argparse
import json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from six import attach, need, sha, OPS, WORDS, BASE


def mapping():
    import numpy as np
    # Compute each warp's operands, then derive destination addresses from lane IDs.
    wi,j = np.ogrid[:5440,:6]
    p = 3*(wi>>5)+np.where(j<4,(wi>>4)&1,2)
    row = np.where(j<4, ((wi>>1)&6)+j//2, (wi>>2)&7)
    col = ((wi&3)*2) + j%2
    need(np.array_equal(np.sort((64*p+row*8+col).ravel()), np.arange(510*64)), 'fragment ownership')
    # Reconstruct the output formula for each way of making a flat thread ID.
    for w in (4,8,16):
        for group in range(170):
            bx,tx,jj,h = np.ogrid[:32//w,:32*w,:6,:4]
            bx=bx+group*(32//w)
            flat=bx*32*w+tx
            warp=flat//32
            lane=flat%32
            rr=16*row[warp,jj]+lane//4+8*(h//2)
            cc=8*col[warp,jj]+2*(lane%4)+h%2
            dest=p[warp,jj]*8192+64*rr+cc
            need(np.array_equal(np.sort(dest.ravel()),np.arange(3*8192)+group*3*8192), 'lane coverage')
            need(np.array_equal(warp,bx*w+tx//32),'thread address')
    need(5440*6*16*8==WORDS and WORDS*2*65536*128==OPS,'work')
    return p.ravel(),row.ravel(),col.ravel()


def oracle(raw,meta,n,layout):
    import numpy as np
    import bits
    # R60 supplies the packed input decoder. Use signed half-unit integer dot products
    # of exactly the selected six fragments; no GPU operations are inferred from this.
    a,b=bits.decode(raw,meta)
    p,r,c=layout
    table=np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],dtype=np.int16)
    a=table[a]
    b=table[b.reshape(510,8,8,8,64)]
    need(int(abs(a).max())*int(abs(b).max())*64*2*n < 2**24,'exact integer accumulation')
    result=np.empty((510,8,16,8,8),dtype='<f4')
    for start in range(0,len(p),512):
        s=slice(start,start+512)
        x,y,z=p[s],r[s],c[s]
        dot=np.einsum('lik,ljk->lij',a[x,y],b[x,y,z],dtype=np.int32,optimize=False)
        factor=np.where(meta[x,8]==0x7e7e7e7e,n/8,n/2).astype('<f4')
        result[x,y,:,z,:]=dot.astype('<f4')*factor[:,None,None]
    return result.reshape(510,128,64)


def controls(root, ref):
    import numpy as np
    attach(root)
    import preflight
    _,data=preflight.replay(ref.resolve(),root/'r61/host.json')
    layout=mapping()
    docs=[]
    for i,((raw,meta),gold,n) in enumerate(data):
        cpu=oracle(raw,meta,n,layout)
        need(np.array_equal(cpu.view('<u4'),gold.view('<u4')), 'reference mismatch')
        distinct=int(np.count_nonzero(meta[0::3,8]!=meta[2::3,8])+np.count_nonzero(meta[1::3,8]!=meta[2::3,8]))
        docs.append(dict(index=i,words=int(cpu.size),scale_differences=distinct,output=sha(cpu.tobytes())))
    # Stress differing metadata/scale choices across the panel boundary even when
    # production test families use a uniform scale.
    import bits
    probes=[]
    data=list(data)
    for i in (0,1):
        (raw,meta),_,n=data[i]
        need(n==(1,32768)[i], 'probe length')
        mixed=meta.copy()
        main,extra=(0x7e7e7e7e,0x7f7f7f7f) if i==0 else (0x7f7f7f7f,0x7e7e7e7e)
        mixed[:,8]=main
        mixed[2::3,8]=extra
        expected=bits.one(raw,mixed,n)
        good=oracle(raw,mixed,n,layout)
        need(np.array_equal(good.view('<u4'),expected.view('<u4')), 'mixed scales')
        wrong=mixed.copy()
        wrong[2::3,8]=wrong[0::3,8]
        diff=int(np.count_nonzero(oracle(raw,wrong,n,layout).view('<u4')!=good.view('<u4')))
        need(diff>0,'cross-panel fault undetected')
        probes.append(dict(index=i,rounds=n,raw=sha(raw.tobytes()),meta=sha(mixed.tobytes()),
                           golden=sha(good.tobytes()),wrong_scale_detected=diff))
        # Exercise both CUDA branches on these inputs. Scored inputs are unchanged.
        data[i]=((raw,mixed),good,n)
    return dict(source='CPU only',r61=docs,words=sum(r['words'] for r in docs),
                layout=WORDS,probes=probes,mixed_scale_words=2*WORDS,
                wrong_scale_detected=sum(r['wrong_scale_detected'] for r in probes),device_result=None),data


if __name__=='__main__':
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('root',type=Path)
    arg.add_argument('reference',type=Path)
    arg.add_argument('--record',type=Path)
    a=arg.parse_args()
    res,_=controls(a.root.resolve(),a.reference)
    if a.record:
        with a.record.open('x',encoding='ascii',newline='\n') as out:
            out.write(json.dumps(res,indent=2,sort_keys=True)+'\n')
    else:
        need(json.loads((BASE/'reference.json').read_bytes())==res,'reference changed')
    print(res['words'],'R61 words checked;',res['wrong_scale_detected'],'wrong scale differences')
