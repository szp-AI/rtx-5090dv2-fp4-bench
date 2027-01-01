"""Exercise lost writes and lost reads without calling a device or retaining any raw result."""
from pathlib import Path
import sys,numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import inputs139 as ins
from base139 import TAGS,need,enc,sha,fast,plans
def run(folder):
    q=plans();n=bytes_=hits=special=0
    returned=np.empty(fast.STRIDE,dtype='u1')
    for k in TAGS:
        data=ins.build(k,folder,q)
        masks=ins.verify(q,k,data)
        for i,r,value in ins.cases(k,data):
            chosen=masks[i,r]
            y=fast.flat(value)
            fast.prefill(np,returned,value)
            host=returned[fast.PAD:-fast.PAD]
            need(np.all(host==np.bitwise_not(y)) and (returned[:fast.PAD]==0x69).all() and
                 (returned[-fast.PAD:]==0x69).all(),'complete inverse')
            if type(chosen) is int:
                need(not np.any(y==chosen),'uniform write footprint')
            else:
                special+=1
                marker=ins.seed(chosen['patches'])
                changed=np.flatnonzero(y==123)
                need(changed.tolist()==chosen['patches'] and (changed%4==2).all() and
                    len(np.unique(changed//4))==len(changed),'fault positions')
                skipped=y.copy()
                skipped[changed]=123
                need(np.array_equal(y,skipped),'old byte cannot detect these omissions')
                for kind,a in (('write',marker),('read',host)):
                    need(not np.any(a==y),'every byte differs')
                    skipped[changed]=a[changed]
                    diff=np.flatnonzero(skipped.view('<u4')!=y.view('<u4'))
                    need(not np.array_equal(skipped.view('<u4'),y.view('<u4')) and
                         np.array_equal(diff,changed//4) and np.all(y[changed]!=skipped[changed]),kind)
                    hits+=len(diff)
            n+=1;bytes_+=len(y)
        del data
        print('CPU reference',k,'results',n,'changed words',hits,flush=True)
    need((n,special,hits)==(68,3,8562) and bytes_==68*fast.BODY,'complete set')
    print('CPU bytes',bytes_,'old coincidences',hits//2,'GPU time unavailable')
if __name__=='__main__':
    need(len(sys.argv)==2,'reference folder')
    run(Path(sys.argv[1]).resolve(strict=True))
