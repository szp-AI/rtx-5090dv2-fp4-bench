"""Exercise a complete CPU-only synthetic buffer at all rotations and test missing and altered bytes."""
from pathlib import Path
import sys,numpy as np,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify114 as v
from verify114 import need,t,PAD,TOKEN
import prefix112
def reject(fn):
    try:fn()
    except ValueError:return 1
    raise ValueError('corruption accepted')
def trial(path,digest):
    q=v.a.plan()
    check=v.Consumer(path,digest)
    vals=np.array(q['possible_final'],dtype='<f4')
    n=t.P*t.WORDS
    seq=np.arange(n,dtype=np.int32)
    # A period of 34 divides 139,264. Repeating without a phase shift makes all strips identical.
    repeated=vals[seq%len(vals)]
    identical=np.empty(t.size(1)+2*PAD,'u1')
    v.initialize(identical,1)
    identical[PAD:-PAD]=prefix112.expected(repeated,1,0)
    check.consume(identical,repeated,1,1,0x96)
    final=vals[(seq+seq//(t.UNIT//4))%len(vals)]
    need(len(set(final.reshape(30,-1)[:,0].tolist()))==30,'distinct displacement witnesses')
    need(final.ctypes.data%16==0 and len(set(vals.tolist()))==34,'all signs')
    valid=negative=omissions=total=0
    for m in t.FOLDS:
        page=np.empty(t.size(m)+2*PAD,'u1')
        v.initialize(page,m)
        for rot in range(30):
            guard=(0x96,0x69)[rot%2]
            source=prefix112.expected(final,m,rot,guard)
            need(len(source)==t.size(m) and not (source==TOKEN).any(),'forbidden byte')
            page[PAD:-PAD]=source
            check.consume(page,final,m,rot,guard)
            need(v.preamble(page),'consume and reset')
            valid+=1;total+=len(source)
            if rot==0:
                page[PAD:-PAD]=source
                v.verify_numpy(page,final,m,rot,guard)
                need(v.preamble(page),'numpy reset')
                # Every byte lane at both ends of a strip, guard edges and host guard changes.
                points={0,1,PAD-1,PAD,2*PAD-1,len(source)-1,len(source)//2}
                if m:
                    for i in range(4):points.update([2*PAD+i,2*PAD+t.UNIT-4+i,len(source)-4+i])
                for pos in sorted(points):
                    page[PAD:-PAD]=source
                    page[PAD+pos]=TOKEN
                    omissions+=reject(lambda:check.consume(page,final,m,rot,guard))
                    need(v.preamble(page),'mismatch resets')
                for pos in (0,PAD-1,len(page)-PAD,len(page)-1):
                    page[PAD:-PAD]=source;page[pos]^=1
                    negative+=reject(lambda:check.consume(page,final,m,rot,guard))
                    page[pos]^=1
                for i in range(8):
                    page[PAD:-PAD]=source;page[PAD+(2*PAD if m else 0)]^=1<<i
                    negative+=reject(lambda:check.consume(page,final,m,rot,guard))
                if m:
                    page[PAD:-PAD]=source
                    negative+=reject(lambda:check.consume(page,final,m,1,guard))
                page[PAD:-PAD]=source
                negative+=reject(lambda:check.consume(page,final,m,rot,0x69))
                negative+=reject(lambda:check.consume(page,final,m,rot,guard))
                args=[page.ctypes.data,len(page),final.ctypes.data,len(final),m,rot,guard]
                for k,alt in [(0,None),(2,None),(1,len(page)-1),(3,len(final)-1),(4,4),(5,30),(6,0),
                          (0,final.ctypes.data),(2,page.ctypes.data+1),(0,page.ctypes.data+1)]:
                    changed=args.copy();changed[k]=alt
                    need(check.fn(*changed)==0,'C parameter validation')
                    negative+=1
    need(valid==120 and total==5131468800,'total')
    print('CPU only rotations',valid,'bytes',total,'missing bytes',omissions,'other failures',negative,'one identical strip ambiguity')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('library',type=Path);ap.add_argument('--sha',default=v.FROZEN)
    q=ap.parse_args();trial(q.library,q.sha)
